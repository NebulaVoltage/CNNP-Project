"""Offline cross-checks using observations, schedule and execution records."""
from collections import Counter

from telemetry.events import serialize
from .config import schedule
from .ground_truth import correlate, features
from .store import lines, read, verify


def audit(directory):
    manifest = verify(directory)
    events = lines(directory/"observations.jsonl")
    execution = lines(directory/"execution_log.jsonl")
    truth = lines(directory/"ground_truth.jsonl")
    plan = read(directory/"schedule.json")
    metrics = read(directory/"telemetry_metrics.json")
    report = read(directory/"correlation_report.json")
    if schedule(manifest["config"]) != plan:
        raise ValueError("schedule changed")
    if Counter(r["index"] for r in execution) != Counter(range(len(plan))):
        raise ValueError("missing or duplicated interaction index")
    for r in execution:
        if not plan[r["index"]].items() <= r.items() or r["status"] != "completed":
            raise ValueError("execution does not follow plan")
    result = correlate(execution, events)
    if (any(report[k] != v for k,v in result.items()) or report["duplicates"]
            or report["unrecorded"] or result["counts"] != {"matched":len(plan)}
            or result["unmatched_events"]):
        raise ValueError("correlation discrepancy")
    by_id = {e["event_id"]:e for e in events}
    for r, recorded in zip(execution, truth, strict=True):
        expected = dict(r, experiment_id=manifest["experiment_id"], seed=manifest["seed"],
                        profile=manifest["config"]["name"])
        if recorded != expected:
            raise ValueError("ground truth mismatch")
        matches = [by_id[k] for k in r["matches"]]
        if (sum(e["bytes_received"] for e in matches) != r["sent"]
                or sum(e["bytes_transmitted"] for e in matches) != r["received"]):
            raise ValueError("service byte discrepancy")
        for e in matches:
            if features(e)["valid"] != (r["family"] != "invalid"):
                raise ValueError("unexpected validation outcome")
    if (metrics["events"] != len(events)
            or metrics["service_rx"] != sum(r["sent"] for r in execution)
            or metrics["service_tx"] != sum(r["received"] for r in execution)
            or metrics["framed_rx"] != metrics["event_body"]+metrics["control_body"]+metrics["framing_rx"]
            or metrics["total"] != sum(metrics[k] for k in ("service_rx","service_tx","framed_rx","framed_tx"))
            or metrics["event_payload"] < sum(len(serialize(e)) for e in events)):
        raise ValueError("telemetry discrepancy")
    return manifest
