import os

import pytest

from traffic_generator.experiment import ROOT, main
from traffic_generator.audit import audit
from traffic_generator.store import lines, read


@pytest.mark.skipif(os.getenv("SPECTRE_LIVE") != "1", reason="requires isolated lab")
def test_smoke():
    old = set(ROOT.glob("smoke-*"))
    main("smoke")
    directory, = set(ROOT.glob("smoke-*"))-old
    manifest = audit(directory)
    assert manifest["observations"] == manifest["interactions"] == 20
    metrics = read(directory/"telemetry_metrics.json")
    events = lines(directory/"observations.jsonl")
    truth = lines(directory/"ground_truth.jsonl")
    assert metrics["framed_rx"] == metrics["event_body"]+metrics["control_body"]+metrics["framing_rx"]
    assert metrics["service_rx"] == sum(e["bytes_received"] for e in events)
    assert metrics["service_tx"] == sum(e["bytes_transmitted"] for e in events)
    assert metrics["ack_bytes"] == metrics["framed_tx"]
    lookup = {e["event_id"]:e for e in events}
    for r in truth:
        assert r["correlation"] == "matched"
        e = lookup[r["matches"][0]]
        assert e["protocol_valid"] == (r["family"] != "invalid")
        assert "family" not in e and "seed" not in e
