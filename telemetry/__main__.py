import asyncio
import json
import signal
import sys
import time

from . import client, server
from .metrics import snapshot


async def main(role):
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    if role == "central":
        await server.Server().run(stop)
    elif role == "node":
        await client.run(stop, sys.argv[2])
    elif role == "idle":
        await stop.wait()
    else:
        raise ValueError(role)


def monitor():
    while True:
        data = snapshot()
        rows = data.pop("nodes")
        adaptive = data.pop("adaptive", {})
        print("\033[2J\033[H", data)
        c = adaptive.get("counters", {})
        q = c.get("requests",0)
        print("MODE",adaptive.get("mode"),"POLICY",adaptive.get("policy"),
              "SCOPE",adaptive.get("scope"),"DURABLE",adaptive.get("durable"))
        print(" ".join(f"{k}={c.get(k,0)}" for k in
                       ("summaries","complete","partial","requests","success","groups","negative_count","failed","bytes")))
        print("BUDGET",adaptive.get("budget"),"MEAN_RESPONSE_MS",
              round(c.get("latency_ms",0)/q,3) if q and not c.get("failed") else None)
        print("CACHE entries/bytes", {k:(v["entries"],v["bytes"]) for k,v in adaptive.get("cache",{}).items()
                                      if "entries" in v and "bytes" in v})
        print("ID SERVICE IP STATE AGE(s) RX TX BODY_RX FRAME_RX FRAME_TX RECONNECTS")
        for key, row in sorted(rows.items()):
            print(key, *(row[k] for k in "service ip state age rx tx body_rx framed_rx framed_tx reconnects".split()))
        print("ID LISTEN ACTIVE DONE REQUESTS SERVICE_RX SERVICE_TX BUFFER DROPS EVENTS")
        for key, row in sorted(rows.items()):
            stats = row["stats"]
            print(key, *(stats.get(k) for k in "listener active completed requests service_rx service_tx buffered dropped".split()), row["events"])
        time.sleep(1)


role = sys.argv[1]
if role == "health":
    from pathlib import Path
    if not Path("/proc/1/cmdline").read_bytes().endswith(b"idle\x00"):
        import os
        snapshot(max(4, 2 * float(os.getenv("HEARTBEAT", "2"))))
elif role == "status":
    print(json.dumps(snapshot()))
elif role == "monitor":
    monitor()
else:
    asyncio.run(main(role))
