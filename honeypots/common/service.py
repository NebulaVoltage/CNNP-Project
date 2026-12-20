import asyncio
from datetime import datetime, timezone
import os
import time
import uuid

from telemetry.events import Buffer, ORIGIN, PORTS, STATS
from telemetry.metrics import log
from .handlers import HANDLERS


class Session:
    def __init__(self, owner, peer):
        self.start = time.monotonic_ns()
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.owner = owner
        self.peer = list(peer)
        self.rx = self.tx = 0
        self.response = self.error = self.previous = None
        self.reason = "complete"
        self.lengths = []
        self.gaps = []
        self.protocol = {"http": dict(method=None, path=None),
                         "ssh": dict(version=None, length=None)}.get(owner.kind, {})

    def fail(self, reason):
        self.reason = self.error = reason

    def record(self, size):
        now = time.monotonic_ns()
        if self.previous is not None:
            self.gaps.append(now-self.previous)
        self.previous = now
        self.lengths.append(size)
        self.owner.stats["requests"] += 1

    async def read(self, delimiter, limit):
        data = bytearray()
        while len(data) < limit:
            chunk = await self.reader.read(1)
            if not chunk:
                if data or not self.lengths:
                    self.fail("invalid")
                else:
                    self.reason = "eof"
                raise EOFError
            data.extend(chunk)
            self.rx += 1
            self.owner.stats["service_rx"] += 1
            if data.endswith(delimiter):
                self.record(len(data))
                return bytes(data)
        self.fail("limit")
        raise EOFError

    async def send(self, data, category):
        self.writer.write(data)
        await self.writer.drain()
        self.tx += len(data)
        self.owner.stats["service_tx"] += len(data)
        self.response = category

    def finish(self):
        o = self.owner
        udp = o.kind == "udp"
        o.stats["completed"] += 1
        o.stats["invalid"] += int(self.error is not None)
        groups = dict(connection=dict(transport="udp" if udp else "tcp"),
                      session=dict(sizes=self.lengths, count=o.stats["requests"] if udp else len(self.lengths)),
                      temporal=dict(gaps_ns=self.gaps), protocol=self.protocol, resources=None,
                      errors=dict(reason=self.reason, invalid=o.stats["invalid"], dropped=o.queue.dropped))
        o.queue.offer(dict(schema_version=1, event_id=uuid.uuid4().hex, session_id=uuid.uuid4().hex,
                           node_id=o.node, service_type=o.kind, timestamp_utc=self.timestamp,
                           monotonic_elapsed_ns=self.start-ORIGIN, source_endpoint=self.peer,
                           destination_endpoint=o.address, bytes_received=self.rx, bytes_transmitted=self.tx,
                           duration_ms=(time.monotonic_ns()-self.start)/1e6,
                           event_type="datagram" if udp else "session_end", protocol_valid=self.error is None,
                           response_category=self.response, error_category=self.error, groups=groups))


class Service(asyncio.DatagramProtocol):
    def __init__(self, kind, node):
        self.kind, self.node = kind, node
        self.queue = Buffer(int(os.getenv("EVENT_CAPACITY", "128")))
        self.stats = dict.fromkeys(STATS, 0)
        self.tasks = set()
        self.previous = None
        self.window = self.used = 0

    async def open(self):
        loop = asyncio.get_running_loop()
        bind = ("0.0.0.0", PORTS[self.kind])
        ip = (await loop.getaddrinfo(os.uname().nodename, None, family=2))[0][4][0]
        self.address = [ip, bind[1]]
        if self.kind == "udp":
            self.socket, _ = await loop.create_datagram_endpoint(lambda: self, local_addr=bind)
        else:
            self.socket = await asyncio.start_server(self.accept, *bind, limit=4096, backlog=16)
        log("listening", service=self.kind, port=bind[1])

    def snapshot(self):
        live = not self.socket.is_closing() if self.kind == "udp" else self.socket.is_serving()
        return dict(self.stats, listener=live, active=len(self.tasks), buffered=len(self.queue.items),
                    dropped=self.queue.dropped, oldest_ms=self.queue.age())

    def datagram_received(self, data, addr):
        now = time.monotonic_ns()
        self.stats["service_rx"] += len(data)
        if now-self.window >= 1_000_000_000:
            self.used, self.window = 0, now
        self.used += 1
        previous, self.previous = self.previous, now
        if self.used > 32:
            self.queue.dropped += 1
            self.stats["requests"] += 1
            self.stats["invalid"] += int(not 1 <= len(data) <= 1024)
            return
        s = Session(self, addr)
        s.rx = len(data)
        s.record(s.rx)
        if previous is not None:
            s.gaps.append(now-previous)
        if not 1 <= s.rx <= 1024:
            s.fail("invalid")
        s.finish()

    def accept(self, reader, writer):
        if len(self.tasks) >= 16:
            self.queue.dropped += 1
            writer.close()
            return
        task = asyncio.create_task(self.handle(reader, writer))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def handle(self, reader, writer):
        s = Session(self, writer.get_extra_info("peername"))
        s.reader, s.writer = reader, writer
        try:
            async with asyncio.timeout(4):
                await HANDLERS[self.kind](s)
        except EOFError:
            pass
        except TimeoutError:
            s.fail("timeout")
        except OSError:
            s.fail("io")
        except Exception as exc:
            log("handler_error", category=type(exc).__name__)
            s.fail("internal")
        finally:
            writer.close()
            s.finish()

    async def close(self):
        self.socket.close()
        if self.kind != "udp":
            await self.socket.wait_closed()
        await asyncio.gather(*self.tasks, return_exceptions=True)
