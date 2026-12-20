"""One central writer. The live window is never a durability boundary."""
import asyncio
import json
import os
from pathlib import Path
import re

from .events import serialize


class Journal:
    def __init__(self, root, scope, limit=8388608):
        if not re.fullmatch("[a-z0-9_-]{1,64}", scope):
            raise ValueError("scope")
        self.path = Path(root)/(scope+".jsonl")
        self.limit = min(limit, 16777216)
        self.keys = set()
        self.slots = asyncio.Semaphore(8)
        self.lock = asyncio.Lock()
        self.duplicates = 0
        self.error = None
        with self.path.open("a+b") as f:
            f.seek(0)
            while line := f.readline(65537):
                if len(line) > 65536:
                    raise OSError("corrupt record")
                if not line.endswith(b"\n"):
                    f.truncate(f.tell()-len(line))
                    break
                self.keys.add(json.loads(line)["event_id"])
            os.fsync(f.fileno())

    def append(self, record):
        key = record["event_id"]
        if key in self.keys:
            self.duplicates += 1
            return False
        data = serialize(record)+b"\n"
        with self.path.open("ab", buffering=0) as f:
            if f.tell()+len(data) > self.limit or len(self.keys) >= 16384:
                raise OSError("journal full")
            if f.write(data) != len(data):
                raise OSError("short write")
            os.fsync(f.fileno())
        self.keys.add(key)
        return True

    async def put(self, record):
        if self.slots.locked():
            raise OSError("journal busy")
        async with self.slots, self.lock:
            if self.error:
                raise OSError(self.error)
            task = asyncio.create_task(asyncio.to_thread(self.append, record))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise
            except OSError as exc:
                self.error = str(exc)
                raise
