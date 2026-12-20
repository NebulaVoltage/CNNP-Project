import asyncio
import os
import random
import time
from contextlib import suppress

from .adaptive import pack
from .catalogue import Cache
from .metrics import publish, log
from .protocol import message, send, receive


async def pause(stop, seconds):
    with suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), seconds)


async def run(stop, service):
    from honeypots.common.service import Service
    listener = Service(service, os.environ["NODE_ID"])
    await listener.open()
    done = asyncio.Event()
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(transmit(done, service, listener))
        await stop.wait()
        await listener.close()
        deadline = time.monotonic()+1
        while listener.queue.items and time.monotonic() < deadline:
            await asyncio.sleep(.05)
        if listener.queue.items:
            log("shutdown_pending", count=len(listener.queue.items))
        done.set()
        listener.queue.ready.set()


async def transmit(stop, service, listener):
    queue = listener.queue
    mode = "A"
    scope = None
    in_flight = None
    cache = Cache(int(os.getenv("CACHE_COUNT","128")),int(os.getenv("CACHE_BYTES","524288")),
                  float(os.getenv("CACHE_TTL","60")))
    node = os.environ["NODE_ID"]
    interval = float(os.getenv("HEARTBEAT", "2"))
    delay = .5
    while not stop.is_set():
        writer = None
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection("central", 9020), 4)
            seq = 0
            due = asyncio.get_running_loop().time()+interval
            while not stop.is_set():
                if not seq:
                    kind = "REGISTER"
                elif asyncio.get_running_loop().time() >= due:
                    kind = "HEARTBEAT"
                    due = asyncio.get_running_loop().time()+interval
                elif queue.items:
                    kind = "EVENT"
                else:
                    with suppress(TimeoutError):
                        async with asyncio.timeout_at(due):
                            await queue.ready.wait()
                    continue
                payload = dict(service=service, stats=listener.snapshot())
                count = 0
                if kind == "EVENT":
                    if in_flight is not None and in_flight != (scope,mode):
                        # Never replay an abandoned selective transaction as a full event.
                        log("scope_changed_drop",node=node)
                        queue.dropped += 1
                        queue.ack()
                        in_flight = None
                        continue
                    in_flight = (scope,mode)
                    if mode=="C" and len(queue.items)<8:
                        await pause(stop,1.4)
                    count = min(len(queue.items),8 if mode=="C" else 1)
                    events = [queue.items[i][1] for i in range(count)]
                    for e in events:
                        cache.add(e)
                    if mode=="D":
                        kind = "OBSERVATION_SUMMARY"
                        payload = cache.add(events[0])
                    elif mode in ("B","C"):
                        kind = "BATCH" if mode=="C" else "PACK"
                        payload = dict(rows=[pack(e) for e in events])
                    else:
                        payload["event"] = events[0]
                else:
                    payload.update(cache=cache.metrics(),mode=mode)
                request = message(kind, node, seq, **payload)
                await send(writer, request)
                reply, _ = await receive(reader, 4)
                expected = "SUMMARY_ACK" if mode=="D" and count else kind+"_ACK"
                if count and mode=="D" and reply["message_type"]=="FEATURE_REQUEST":
                    query = reply["payload"]
                    if not {"groups","rid","id","reply_to"} == set(query):
                        raise ValueError("request fields")
                    if (query.get("reply_to")!=request["message_id"] or query.get("id")!=payload["event_id"]
                            or reply["node_id"]!="central" or reply["sequence_number"]!=seq):
                        raise ValueError("request correlation")
                    category, body = cache.answer(query)
                    request = message(category,node,seq,**body)
                    await send(writer,request)
                    reply,_ = await receive(reader,4)
                    expected = "FEATURE_ACK"
                    if reply["payload"].get("rid")!=query["rid"]:
                        raise ValueError("ack correlation")
                if (reply["message_type"] != expected or reply["node_id"] != "central"
                        or reply["sequence_number"] != seq
                        or reply["payload"].get("reply_to") != request["message_id"]):
                    raise ValueError("bad acknowledgement")
                publish(node=node, ack=seq, timestamp=time.time())
                if seq == 0:
                    log("registered", node=node)
                else:
                    delay = .5
                seq += 1
                if count and scope and not reply["payload"].get("durable"):
                    raise ValueError("missing durable ack")
                if not count:
                    scope = reply["payload"].get("scope")
                    mode = reply["payload"].get("mode","A")
                if count:
                    in_flight = None
                for _ in range(count):
                    queue.ack()
            await send(writer, message("DISCONNECT", node, seq))
        except (OSError, ValueError, asyncio.IncompleteReadError) as exc:
            log("connection_failure", node=node, error=repr(exc))
        finally:
            if writer:
                writer.close()
        if not stop.is_set():
            await pause(stop, random.uniform(delay/2, delay))
        delay = min(16, delay*2)
