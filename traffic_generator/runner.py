"""Runs only inside the existing traffic container."""
import asyncio
import json
from pathlib import Path
import socket
import sys
import time

from .config import schedule
from telemetry.events import PORTS

VALID = dict(http=b"GET / HTTP/1.0\r\n\r\n", ftp=b"NOOP\r\nQUIT\r\n",
             ssh=b"SSH-2.0-Lab\r\n", tcp=b"one\n", udp=b"lab")
INVALID = dict(http=b"OTHER / HTTP/1.0\r\n\r\n", ftp=b"OTHER\r\n",
               ssh=b"OTHER\r\n", tcp=b"one", udp=bytes(1025))


async def interact(item):
    service = item["service"]
    endpoint = ("spectre-"+service, PORTS[service])
    data = (INVALID if item["family"] == "invalid" else VALID)[service]
    if service == "tcp":
        data *= item["lines"]
    row = dict(item, started=time.time(), local=None, target=None, sent=0, received=0,
               status="completed", expected_events=1)
    writer = None
    try:
        async with asyncio.timeout(4):
            if service == "udp":
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.connect(endpoint)
                    row.update(local=sock.getsockname(), target=sock.getpeername())
                    row["sent"] = sock.send(data)
            else:
                reader, writer = await asyncio.open_connection(*endpoint, family=socket.AF_INET)
                row.update(local=writer.get_extra_info("sockname"), target=writer.get_extra_info("peername"))
                writer.write(data)
                await writer.drain()
                row["sent"] = len(data)
                writer.write_eof()
                row["received"] = len(await reader.read())
    except OSError as exc:
        row["status"] = type(exc).__name__
    finally:
        if writer:
            writer.close()
    row["ended"] = time.time()
    print(json.dumps(row), flush=True)


async def run(c, cancelled):
    plan = schedule(c)
    slots = asyncio.Semaphore(c["concurrency"])
    await asyncio.sleep(c["warmup"])
    start = time.monotonic()
    earliest = start
    async with asyncio.TaskGroup() as group:
        for item in plan:
            due = max(earliest, start+item["offset_ms"]/1000)
            await asyncio.sleep(max(0, due-time.monotonic()))
            await slots.acquire()
            if cancelled() or time.monotonic()-start >= c["duration"]:
                break
            task = group.create_task(interact(item))
            task.add_done_callback(lambda _: slots.release())
            earliest = time.monotonic()+1/c["rate"]


if __name__ == "__main__":
    import os
    if os.uname().nodename != "spectre-traffic":
        raise SystemExit("traffic container only")
    asyncio.run(run(json.loads(sys.argv[1]), Path("/tmp/cancel").exists))
