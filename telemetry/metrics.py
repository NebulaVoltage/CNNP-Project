import json
import time
from pathlib import Path

STATE = Path("/tmp/state.json")


def log(event, **fields):
    print(json.dumps(dict(timestamp=time.time(), event=event, **fields)), flush=True)


def publish(**fields):
    temp = STATE.with_suffix(".new")
    temp.write_text(json.dumps(dict(updated=time.monotonic(), **fields)))
    temp.replace(STATE)


def snapshot(max_age=4):
    data = json.loads(STATE.read_text())
    if time.monotonic() - data["updated"] > max_age:
        raise ValueError("stale snapshot")
    return data
