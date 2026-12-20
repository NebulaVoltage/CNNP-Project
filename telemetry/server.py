import asyncio
import os
from collections import Counter, OrderedDict
from pathlib import Path
from .events import validate_event, sizes, serialize
import time
from contextlib import suppress

from .adaptive import Adaptive, unpack
from .metrics import log, publish
from .protocol import message, receive, send
from .registry import Registry


class Server:
    def __init__(self):
        self.nodes = Registry()
        self.timeout = float(os.getenv("OFFLINE", "6"))
        self.tasks = set()
        self.adaptive = Adaptive()
        self.events = OrderedDict()
        self.totals = Counter()
        self.dirty = True

    async def handle(self, reader, writer):
        self.tasks.add(asyncio.current_task())
        node = None
        try:
            m, size = await receive(reader)
            key = m["node_id"]
            node = self.nodes.register(m, size, writer)
            while node.writer is writer:
                a = self.adaptive
                a.charge(m["message_type"],size)
                kind = m["message_type"]
                if kind == "DISCONNECT":
                    break
                reply = None
                response = kind+"_ACK" if kind!="STATUS" else kind
                if kind=="OBSERVATION_SUMMARY":
                    response,reply = await a.selective(m,reader,writer,node,size)
                if response:
                    extra = dict(durable=bool(a.journal))
                    if kind in ("REGISTER","HEARTBEAT"):
                        extra.update(mode=a.mode,scope=a.config.get("scope"))
                        cache = m["payload"].get("cache")
                        if isinstance(cache,dict) and all(type(v) is int for v in cache.values()):
                            a.cache[key] = dict(cache,mode=m["payload"].get("mode"))
                    if kind=="EVENT":
                        extra["state"]="ONLINE"
                    reply = reply or message(response,"central",node.seq,reply_to=m["message_id"],**extra)
                    count = await send(writer,reply)
                    a.charge(response,count)
                    if response.endswith("_ACK"):
                        node.ack_bytes += count
                    node.tx += 1
                    node.framed_tx += count
                if node.writer is not writer or writer.is_closing():
                    break
                if kind == "REGISTER":
                    node.transition("ONLINE")
                m, size = await receive(reader, self.timeout + 1)
                if writer is not node.writer or writer.is_closing():
                    break
                if m["node_id"] != key or m["message_type"] not in ("STATUS", "DISCONNECT", "HEARTBEAT", "EVENT","PACK","BATCH","OBSERVATION_SUMMARY"):
                    raise ValueError("session")
                kind = m["message_type"]
                if self.adaptive.mode == "D" and kind in ("EVENT","PACK","BATCH"):
                    raise ValueError("selective scope")
                events = []
                if kind=="EVENT":
                    events = [m["payload"].get("event")]
                elif kind in ("PACK","BATCH"):
                    rows = m["payload"].get("rows")
                    if not isinstance(rows,list) or not 1<=len(rows)<=8:
                        raise ValueError("batch")
                    events = [unpack(r) for r in rows]
                    if kind=="BATCH":
                        self.adaptive.metrics["batch_overhead"] += size-sum(len(serialize(r)) for r in rows)
                        self.adaptive.metrics["batches"] += 1
                for e in events:
                    validate_event(e,key,node.service)
                node.accept(m,size)
                if events:
                    node.event_body += size-4
                for e in events:
                    await self.adaptive.store(e)
                    node.event_payload += len(serialize(e))
                    identity = (key, e["event_id"])
                    if identity not in self.events:
                        self.events[identity] = serialize(e)
                        if len(self.events) > 256:
                            self.events.popitem(last=False)
                        node.events += 1
                        self.adaptive.metrics["complete"] += 1
                        node.group_sizes = sizes(e)
                        self.totals[node.service] += 1
                        self.dirty = True
        except (ValueError, TimeoutError) as exc:
            log("rejected", reason=type(exc).__name__)
            with suppress(OSError):
                count = await send(writer, message("ERROR", "central", 0, code="INVALID_OR_TIMEOUT"))
                self.adaptive.charge("ERROR",count)
                if node:
                    node.tx += 1
                    node.framed_tx += count
        except (OSError, asyncio.IncompleteReadError) as exc:
            if self.adaptive.journal and self.adaptive.journal.error:
                log("storage_error",reason=type(exc).__name__)
            pass
        finally:
            if node and node.writer is writer:
                node.transition("OFFLINE")
            writer.close()
            self.tasks.discard(asyncio.current_task())

    async def run(self, stop):
        start = time.monotonic()
        async with await asyncio.start_server(self.handle, "0.0.0.0", 9020):
            log("listening", port=9020)
            while not stop.is_set():
                try:
                    self.adaptive.refresh()
                except (OSError,ValueError) as exc:
                    log("configuration_error",reason=type(exc).__name__)
                now = time.monotonic()
                for node in self.nodes.values():
                    node.expire(now, self.timeout)
                rows = {k: n.view(now) for k, n in self.nodes.items()}
                if self.dirty:
                    temp = Path("/tmp/events.new")
                    temp.write_bytes(b"".join(line+b"\n" for line in self.events.values()))
                    temp.replace("/tmp/events.jsonl")
                    self.dirty = False
                publish(adaptive=self.adaptive.status(), protocol_events=dict(self.totals), retained=len(self.events), central="ONLINE", uptime=int(now-start), registered=len(rows),
                        online=sum(n.state == "ONLINE" for n in self.nodes.values()), nodes=rows)
                await asyncio.sleep(.25)
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
