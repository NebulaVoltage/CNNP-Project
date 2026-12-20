import asyncio
import os
from collections import Counter, OrderedDict
from pathlib import Path
from .events import validate_event, sizes, serialize
import time
from contextlib import suppress

from .metrics import log, publish
from .protocol import message, receive, send
from .registry import Registry


class Server:
    def __init__(self):
        self.nodes = Registry()
        self.timeout = float(os.getenv("OFFLINE", "6"))
        self.tasks = set()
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
                kind = m["message_type"]
                if kind == "DISCONNECT":
                    break
                reply = message(kind + "_ACK" if kind != "STATUS" else kind,
                                "central", node.seq, reply_to=m["message_id"], state="ONLINE")
                count = await send(writer, reply)
                if kind in ("REGISTER", "HEARTBEAT", "EVENT"):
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
                if m["node_id"] != key or m["message_type"] not in ("STATUS", "DISCONNECT", "HEARTBEAT", "EVENT"):
                    raise ValueError("session")
                event = m["message_type"] == "EVENT"
                if event:
                    e = m["payload"].get("event")
                    validate_event(e, key, node.service)
                node.accept(m, size)
                if event:
                    node.event_body += size-4
                    node.event_payload += len(serialize(e))
                    identity = (key, e["event_id"])
                    if identity not in self.events:
                        self.events[identity] = serialize(e)
                        if len(self.events) > 256:
                            self.events.popitem(last=False)
                        node.events += 1
                        node.group_sizes = sizes(e)
                        self.totals[node.service] += 1
                        self.dirty = True
        except (ValueError, TimeoutError) as exc:
            log("rejected", reason=type(exc).__name__)
            with suppress(OSError):
                count = await send(writer, message("ERROR", "central", 0, code="INVALID_OR_TIMEOUT"))
                if node:
                    node.tx += 1
                    node.framed_tx += count
        except (OSError, asyncio.IncompleteReadError):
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
                now = time.monotonic()
                for node in self.nodes.values():
                    node.expire(now, self.timeout)
                rows = {k: n.view(now) for k, n in self.nodes.items()}
                if self.dirty:
                    temp = Path("/tmp/events.new")
                    temp.write_bytes(b"".join(line+b"\n" for line in self.events.values()))
                    temp.replace("/tmp/events.jsonl")
                    self.dirty = False
                publish(protocol_events=dict(self.totals), retained=len(self.events), central="ONLINE", uptime=int(now-start), registered=len(rows),
                        online=sum(n.state == "ONLINE" for n in self.nodes.values()), nodes=rows)
                await asyncio.sleep(.25)
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
