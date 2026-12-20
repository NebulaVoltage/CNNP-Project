import hashlib
import json
from telemetry.events import serialize


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf8")


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


class Sink:
    def __init__(self, directory, cap, previous):
        self.path = directory/"observations.jsonl"
        self.path.touch(exist_ok=False)
        self.limit = cap
        self.previous = set(previous)
        self.seen = {}
        self.duplicates = 0

    def ingest(self, events):
        batch = set()
        with self.path.open("ab", buffering=0) as out:
            for e in events:
                key = e["event_id"]
                if key in self.previous:
                    continue
                data = serialize(e)+b"\n"
                if key in batch or (key in self.seen and self.seen[key] != data):
                    self.duplicates += 1
                batch.add(key)
                if key in self.seen:
                    continue
                if out.tell()+len(data) > self.limit:
                    raise OSError("observation byte limit")
                if out.write(data) != len(data):
                    raise OSError("short write")
                self.seen[key] = data


def verify(directory):
    manifest = read(directory/"experiment_manifest.json")
    if manifest["status"] != "complete":
        raise ValueError(manifest["status"])
    for name, checksum in manifest["checksums"].items():
        if digest(directory/name) != checksum:
            raise ValueError(name)
    events = lines(directory/"observations.jsonl")
    truth = lines(directory/"ground_truth.jsonl")
    ids = {e["event_id"] for e in events}
    if (len(ids) != len(events) or len(events) != manifest["observations"]
            or len(truth) != manifest["interactions"]
            or ids != {k for r in truth for k in r["matches"]}):
        raise ValueError("count mismatch")
    return manifest
