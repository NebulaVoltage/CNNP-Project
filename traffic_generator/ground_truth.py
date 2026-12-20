from collections import Counter
from datetime import datetime
from telemetry.events import validate_event


def correlate(rows, events):
    unmatched, ambiguous = [], []
    for r in rows:
        r.update(matches=[], uncertain=False)
    for e in events:
        t = datetime.fromisoformat(e["timestamp_utc"]).timestamp()
        choices = [r for r in rows if r["service"] == e["service_type"]
                   and r["local"] == e["source_endpoint"] and r["target"] == e["destination_endpoint"]
                   and r["started"]-.25 <= t <= r["ended"]+.25]
        if len(choices) == 1:
            choices[0]["matches"].append(e["event_id"])
        elif choices:
            ambiguous.append(e["event_id"])
            for r in choices:
                r["uncertain"] = True
        else:
            unmatched.append(e["event_id"])
    counts = Counter()
    for r in rows:
        n = len(r["matches"])
        state = "ambiguous" if r["uncertain"] or n > r["expected_events"] else (
            "matched" if n == r["expected_events"] else "missing")
        r["correlation"] = state
        counts[state] += 1
    return dict(counts=dict(counts), unmatched_events=unmatched, ambiguous_events=ambiguous)


def features(event, phase="end"):
    if phase != "end":
        raise ValueError("completed sessions only")
    validate_event(event, event["node_id"], event["service_type"])
    g = event["groups"]
    return dict(duration=event["duration_ms"], rx=event["bytes_received"], tx=event["bytes_transmitted"],
                valid=event["protocol_valid"], sizes=g["session"]["sizes"], gaps=g["temporal"]["gaps_ns"],
                protocol=g["protocol"], reason=g["errors"]["reason"])
