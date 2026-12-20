"""Host-side experiment ownership of the single trusted central journal."""
from contextlib import contextmanager
import json
from pathlib import Path
import time

ROOT = Path("datasets/journal")


@contextmanager
def scope(state, name, **options):
    ROOT.mkdir(exist_ok=True,parents=True)
    active = ROOT/"active.json"
    path = ROOT/(name+".jsonl")
    if active.exists() or path.exists():
        raise RuntimeError("journal already active or name reused")
    tmp = ROOT/(name+".tmp")
    tmp.write_text(json.dumps(dict(scope=name,**options)))
    tmp.replace(active)
    try:
        deadline = time.monotonic()+15
        while time.monotonic()<deadline:
            a = state()["adaptive"]
            if (a["scope"]==name and len(a["cache"])==5
                    and all(v["mode"]==a["mode"] for v in a["cache"].values())):
                break
            time.sleep(.45)
        else:
            raise RuntimeError("scope not ready")
        yield path
    finally:
        active.unlink()
        time.sleep(.6)
