import asyncio
import os
import random
import time
from contextlib import suppress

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
                if kind == "EVENT":
                    payload["event"] = queue.items[0][1]
                request = message(kind, node, seq, **payload)
                await send(writer, request)
                reply, _ = await receive(reader, 4)
                if (reply["message_type"] != kind + "_ACK" or reply["node_id"] != "central"
                        or reply["sequence_number"] != seq
                        or reply["payload"].get("reply_to") != request["message_id"]):
                    raise ValueError("bad acknowledgement")
                publish(node=node, ack=seq, timestamp=time.time())
                if seq == 0:
                    log("registered", node=node)
                else:
                    delay = .5
                seq += 1
                if kind == "EVENT":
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
