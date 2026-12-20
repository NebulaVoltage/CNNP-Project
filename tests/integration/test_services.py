import json
import os
import subprocess
import time

import pytest

from telemetry.events import PORTS, serialize, sizes, validate_event

pytestmark = pytest.mark.skipif(os.getenv("SPECTRE_LIVE") != "1", reason="requires lab")


def execute(role, *args):
    return subprocess.check_output(["docker", "exec", "spectre-"+role, *args], text=True, timeout=15)


def export():
    return [json.loads(line) for line in execute("central", "cat", "/tmp/events.jsonl").splitlines()]


def status():
    rows = json.loads(execute("central", "python", "-m", "telemetry", "status"))["nodes"]
    return {n["service"]: n for n in rows.values()}


def test_live_events():
    old = {e["event_id"] for e in export()}
    before = status()
    expected = json.loads(execute("traffic", "python", "check.py"))
    for _ in range(16):
        time.sleep(.5)
        after = status()
        if all(n["heartbeat"] and n["heartbeat"] > (before[k]["heartbeat"] or 0)
               and n["events"] > before[k]["events"] and not n["stats"]["buffered"]
               for k,n in after.items()):
            break
    else:
        pytest.fail("events or heartbeats missing")
    events = [e for e in export() if e["event_id"] not in old]
    assert sorted(expected) == sorted([e["service_type"], e["bytes_received"], e["bytes_transmitted"]]
                                      for e in events)
    assert len({e["event_id"] for e in events}) == 6
    for kind in PORTS:
        n, prev = after[kind], before[kind]
        assert n["state"] == "ONLINE" and n["stats"]["listener"]
        assert n["reconnects"] == prev["reconnects"]
        subset = [e for e in events if e["service_type"] == kind]
        for e in subset:
            validate_event(e, e["node_id"], kind)
            assert e["protocol_valid"]
        assert n["group_sizes"] == sizes(subset[-1])
        assert n["event_payload"]-prev["event_payload"] == sum(len(serialize(e)) for e in subset)
        assert n["control_body"] + n["event_body"] + 4*n["rx"] == n["framed_rx"]
        assert n["control_tx"] + n["ack_bytes"] == n["framed_tx"]
        for stat, field in [("service_rx","bytes_received"), ("service_tx","bytes_transmitted")]:
            assert n["stats"][stat]-prev["stats"][stat] == sum(e[field] for e in subset)
        assert n["stats"]["dropped"] == prev["stats"]["dropped"]
