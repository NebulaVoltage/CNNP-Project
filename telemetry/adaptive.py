"""Compact encodings and central selective transactions."""
from collections import Counter, OrderedDict
import json
from pathlib import Path
import re
import time

from .catalogue import GROUPS, catalogue
from .events import require, serialize
from .journal import Journal
from .policies import Budget, Static, View
from .protocol import encode, message, receive, send

FIELDS = """schema_version event_id node_id service_type session_id event_type timestamp_utc
monotonic_elapsed_ns source_endpoint destination_endpoint bytes_received bytes_transmitted
duration_ms protocol_valid response_category error_category""".split()


def pack(event):
    return [event[k] for k in FIELDS]+[event["groups"][g] for g in GROUPS]


def unpack(row):
    require(isinstance(row,list) and len(row)==len(FIELDS)+len(GROUPS))
    return dict(zip(FIELDS,row[:len(FIELDS)]),groups=dict(zip(GROUPS,row[len(FIELDS):])))


def estimate(lengths, groups):
    # Fixed tuple, identifiers, receipt and envelope allowance plus variable values.
    return 600+sum(lengths[g]+2*len(g)+6 for g in groups)


class Adaptive:
    def __init__(self, root=Path("/journal")):
        self.root = root
        self.config = None
        self.configure({})

    def configure(self,c):
        if self.config == c:
            return
        mode = c.get("mode","A")
        require(mode in ("A","B","C","D"))
        journal = Journal(self.root,c["scope"],c.get("limit",8388608)) if c else None
        self.journal = journal
        self.policy = Static(c.get("policy","FULL"),c.get("seed",31))
        self.budget = Budget(**c.get("budget",{}))
        self.config,self.mode = c,mode
        self.metrics = Counter()
        self.cache = {}
        self.records = OrderedDict()
        self.pending = {}
        self.attempts = OrderedDict()

    def refresh(self):
        if self.pending:
            return
        file = self.root/"active.json"
        self.configure(json.loads(file.read_bytes()) if file.exists() else {})

    def status(self):
        return dict(mode=self.mode,policy=self.policy.name,scope=self.config.get("scope"),
                    counters=dict(self.metrics),budget=self.budget.metrics(),cache=self.cache,
                    retained=len(self.records),durable=len(self.journal.keys) if self.journal else None,
                    storage_error=self.journal.error if self.journal else None,
                    duplicates=self.journal.duplicates if self.journal else 0)

    def charge(self,kind,n,acquisition=False):
        self.metrics[kind] += n
        self.metrics["bytes"] += n
        self.metrics["framing"] += 4
        if not acquisition:
            self.budget.control += n

    async def store(self,record):
        if self.journal:
            return await self.journal.put(record)
        return True

    async def selective(self,m,reader,writer,node,size):
        s = m["payload"]
        require(set(s)=={"event_id","start","ready","expires","sizes"})
        key,owner,seq = s["event_id"],m["node_id"],m["sequence_number"]
        require(isinstance(key,str) and re.fullmatch("[a-f0-9]{32}",key))
        require(all(type(s[k]) in (float,int) for k in ("start","ready","expires")))
        require(isinstance(s["sizes"],list) and len(s["sizes"])==6 and s["sizes"][-1]==0
                and all(type(n) is int and 0<=n<=4096 for n in s["sizes"]))
        meta = catalogue(s)
        lengths = {g:v["bytes"] for g,v in meta.items() if v["bytes"]}
        now = time.time()
        record = dict(event_id=key,node=owner,service=node.service,summary=s,received=now,
                      acquired={}, unavailable=[g for g in GROUPS if g not in lengths],
                      pending=[],acquired_at={},cost=size,state="partial")
        self.metrics["summaries"] += 1
        self.metrics["summary_payload"] += len(serialize(s))
        view = View({},meta,{g:estimate(lengths,[g]) for g in lengths},
                    self.budget.remaining(owner,key),max(0,now-s["start"]),(),node.state=="ONLINE")
        previous = self.attempts.get(key)
        retry,groups = previous if previous else (0,self.policy.choose(view))
        if retry:
            self.metrics["retry_bytes"] += size
        if self.journal and key in self.journal.keys:
            self.metrics["duplicate_summaries"] += 1
            return "SUMMARY_ACK",None
        token = key
        cap = 1536+sum(lengths[g] for g in groups)
        if groups and retry<2 and self.budget.reserve(token,owner,key,cap):
            record["pending"] = groups
            self.pending[key] = record
            self.attempts[key] = (retry+1,groups)
            if len(self.attempts)>1024:
                self.attempts.popitem(last=False)
            t = time.monotonic()
            spent = 0
            try:
                req = message("FEATURE_REQUEST","central",seq,id=key,groups=groups,rid=token,
                              reply_to=m["message_id"])
                sent = await send(writer,req)
                self.charge("request",sent,True)
                spent += sent
                node.tx += 1
                node.framed_tx += sent
                self.metrics["requests"] += 1
                res,n = await receive(reader,2)
                spent += n
                kind = res["message_type"]
                self.charge("response" if kind=="FEATURE_RESPONSE" else "negative",n,True)
                require(kind in ("FEATURE_RESPONSE","FEATURE_EXPIRED","FEATURE_UNAVAILABLE"))
                p = res["payload"]
                require(res["node_id"]==owner and res["sequence_number"]==seq and
                        set(p)=={"rid","id","values","missing"} and p["rid"]==token and p["id"]==key)
                values = p["values"]
                require(isinstance(values,dict) and set(values)<=set(groups))
                require(p["missing"]==[g for g in groups if g not in values])
                require(all(len(serialize(v))==lengths[g] for g,v in values.items()))
                require((kind=="FEATURE_RESPONSE")==bool(values))
                node.rx += 1
                node.body_rx += n-4
                node.framed_rx += n
                record.update(acquired=values,acquired_at={g:time.time() for g in values},pending=[])
                record["unavailable"].extend(p["missing"])
                if kind=="FEATURE_EXPIRED":
                    record["state"]="expired"
                self.metrics["groups"] += len(values)
                self.metrics["success"] += int(bool(values))
                self.metrics["negative_count"] += int(bool(p["missing"]))
                ack = message("FEATURE_ACK","central",seq,rid=token,reply_to=res["message_id"],durable=bool(self.journal))
                ack_size = len(encode(ack))
                predicted = estimate(lengths,groups)
                self.metrics["predicted"] += predicted
                self.metrics["absolute_error"] += abs(predicted-spent-ack_size)
                record["cost"] += spent+ack_size
                record["estimate"] = predicted
                record["request"] = req["payload"]
                record["response"] = p
                record["latency_ms"] = (time.monotonic()-t)*1000
                self.metrics["latency_ms"] += record["latency_ms"]
                record["state"] = "complete" if set(values)==set(lengths) else record["state"]
                record["unrequested"] = sorted(set(lengths)-set(groups))
                await self.store(record)
                # Hold the reservation through the final write.
                spent += await send(writer,ack)
                self.charge("feature_ack",ack_size,True)
                node.tx += 1
                node.framed_tx += ack_size
                node.ack_bytes += ack_size
            except BaseException:
                self.metrics["failed"] += 1
                raise
            finally:
                self.pending.pop(key,None)
                self.budget.settle(token,spent)
                if retry:
                    self.metrics["retry_bytes"] += spent
        else:
            record["unrequested"] = list(lengths)
            if retry>=2:
                record["state"]="failed"
            ack = message("SUMMARY_ACK","central",seq,reply_to=m["message_id"],durable=bool(self.journal))
            record["cost"] += len(encode(ack))
            await self.store(record)
        self.metrics[record["state"]] += 1
        self.records[key] = record
        if len(self.records)>256:
            self.records.popitem(last=False)
        node.events += 1
        return (None,None) if "request" in record else ("SUMMARY_ACK",ack)
