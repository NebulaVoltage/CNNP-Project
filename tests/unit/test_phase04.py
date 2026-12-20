import asyncio
import json
from pathlib import Path
import time

import pytest

from telemetry.adaptive import Adaptive, pack, unpack
from telemetry.catalogue import Cache, GROUPS, catalogue
from telemetry.events import serialize
from telemetry.journal import Journal
from telemetry.policies import Budget, POLICIES, Static, View, trailing
from telemetry.protocol import encode, message, receive, send
from telemetry.server import Server

EVENT = json.loads(Path("docs/sample.jsonl").read_bytes().splitlines()[0])


def test_recovery(tmp_path):
    async def exercise():
        store = Journal(tmp_path,"one")
        assert sum(await asyncio.gather(*(store.put(EVENT) for _ in range(5)))) == 1
        with store.path.open("ab") as f:
            f.write(b'{"partial"')
        recovered = Journal(tmp_path,"one")
        assert not await recovered.put(EVENT)
        assert recovered.path.read_bytes() == serialize(EVENT)+b"\n"
        full = Journal(tmp_path,"two",50)
        with pytest.raises(OSError):
            await full.put(EVENT)
        assert full.error and not full.keys
        assert await Journal(tmp_path,"two").put(EVENT)
    asyncio.run(exercise())


def test_cache():
    c = Cache(1)
    summary = c.add(EVENT)
    meta = catalogue(summary)
    assert meta["resources"]["available_at"] is None
    assert meta["protocol"]["available_at"] >= meta["protocol"]["observed"]
    q = dict(id=EVENT["event_id"],rid="c"*32,groups=["protocol","resources"])
    kind,p = c.answer(q)
    assert kind=="FEATURE_RESPONSE" and p["missing"]==["resources"]
    assert c.answer(q)==(kind,p) and c.repeats==1
    with pytest.raises(ValueError):
        c.answer(q | {"groups":["session"]})
    with pytest.raises(ValueError):
        c.answer(q | {"groups":["file"]})
    assert c.answer(q | {"groups":["resources"],"rid":"d"*32})[0]=="FEATURE_UNAVAILABLE"
    c.add(EVENT | {"event_id":"a"*32})
    assert c.answer(q)[0]=="FEATURE_EXPIRED" and c.evictions==1
    c = Cache(limit=12)
    c.add(EVENT)
    assert c.bytes==0
    c = Cache(ttl=.001)
    c.add(EVENT)
    time.sleep(.01)
    assert c.answer(q)[0]=="FEATURE_EXPIRED" and c.expired==1


def test_budget():
    async def exercise():
        b = Budget(global_bytes=100, node_bytes=80,observation_bytes=60,window_bytes=90,outstanding=3)
        async def attempt(i):
            if b.reserve(i,str(i%2),str(i),30):
                await asyncio.sleep(0)
                b.settle(i,25)
        await asyncio.gather(*(attempt(i) for i in range(40)))
        assert b.used["all"]==75 and b.denied==37 and not b.pending
        assert not b.reserve("t","x","x",16)
        assert b.reserve("t","x","x",15)
        b.settle("t",16)
        assert b.violations==1
        b = Budget(total=100)
        b.control=101
        assert b.metrics()["infeasible"] and not b.reserve(1,"x","x",1)
    asyncio.run(exercise())


@pytest.mark.parametrize("policy",POLICIES)
def test_policy(policy):
    meta = catalogue(Cache().add(EVENT))
    costs = {g:meta[g]["bytes"] for g in GROUPS[:-1]}
    v = View({},meta,costs,5000,0,(),True)
    decision = Static(policy,31).choose(v)
    assert decision == Static(policy,31).choose(v)
    assert "resources" not in decision and not v.acquired
    assert not any("values" in x for x in meta.values())
    assert bool(decision)==(policy!="SUMMARY_ONLY")
    if policy=="LOWEST_COST_FIRST":
        assert costs[decision[0]]==min(costs.values())


def test_causal_window():
    rows = [dict(received=t,summary=dict(start=s,ready=r)) for s,r,t in
            [(2,3,4),(3,4,5),(4,6,6),(4,4,7),(0,1,2)]]
    w = trailing(rows,5,4)
    assert w["count"]==2 and w["mean_gap"]==1 and w["available_at"]==5


def test_packed():
    assert unpack(pack(EVENT))==EVENT
    assert len(encode(message("PACK","http",1,rows=[pack(EVENT)]))) < len(encode(message("EVENT","http",1,event=EVENT)))


@pytest.mark.parametrize("case",["batch","subset","timeout","wrong","storage","expired","negative"])
def test_socket_transaction(tmp_path,case):
    async def exercise():
        app = Server()
        app.adaptive = Adaptive(tmp_path)
        a = app.adaptive
        a.configure(dict(scope="run", mode="C" if case=="batch" else "D",
                         policy="FIXED_SUBSET",limit=20 if case=="storage" else 800000))
        async with await asyncio.start_server(app.handle,"127.0.0.1",0) as listener:
            r,w = await asyncio.open_connection(*listener.sockets[0].getsockname())
            node = EVENT["node_id"]
            await send(w,message("REGISTER",node,0,service=EVENT["service_type"]))
            await receive(r)
            if case=="batch":
                rows = [pack(EVENT),pack(EVENT | {"event_id":"3"*32})]
                await send(w,message("BATCH",node,1,rows=rows))
                ack,_ = await receive(r)
                assert ack["message_type"]=="BATCH_ACK" and ack["payload"]["durable"]
                assert len(a.journal.keys)==2
            else:
                cache = Cache()
                summary = cache.add(EVENT)
                sent = await send(w,message("OBSERVATION_SUMMARY",node,1,**summary))
                req,n = await receive(r)
                assert req["message_type"]=="FEATURE_REQUEST"
                if case=="timeout":
                    ack,_ = await receive(r,4)
                    assert ack["message_type"]=="ERROR" and not a.budget.pending
                else:
                    if case=="expired":
                        cache = Cache()
                    kind,p = cache.answer(req["payload"])
                    if case=="negative":
                        kind = "FEATURE_UNAVAILABLE"
                        p.update(values={},missing=req["payload"]["groups"])
                    if case=="wrong":
                        p["rid"]="bad"
                    m = await send(w,message(kind,node,1,**p))
                    if case=="storage":
                        with pytest.raises(asyncio.IncompleteReadError):
                            await receive(r)
                        assert a.journal.error and not a.journal.keys
                    else:
                        ack,k = await receive(r)
                        if case=="wrong":
                            assert ack["message_type"]=="ERROR" and not a.journal.keys
                        else:
                            assert ack["message_type"]=="FEATURE_ACK" and ack["payload"]["durable"]
                            record = json.loads(a.journal.path.read_bytes())
                            assert record["cost"]==sent+n+m+k
                            assert a.budget.used["all"]==n+m+k
                            assert set(record["acquired"])==set(p["values"])
                            assert a.metrics["absolute_error"]==abs(record["estimate"]-n-m-k)
            w.close()
    asyncio.run(exercise())
