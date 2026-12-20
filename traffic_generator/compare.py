"""Reduce matched, fully reconciled aggregate measurements without reading raw data."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
from .phase04 import MODES
from .store import read, save

OUT = Path("benchmarks/phase04")


def compare(rows):
    buckets = defaultdict(list)
    if len(rows)!=32:
        raise ValueError("expected 4 schedule blocks")
    for offset in range(0,len(rows),8):
        block = rows[offset:offset+8]
        if ([(r["mode"],r["policy"]) for r in block]!=MODES
                or len({r["schedule"] for r in block})!=1):
            raise ValueError("unmatched schedule")
        for r in block:
            c,b = r["costs"],r["budget"]
            if b["used"] != sum(c.get(k,0) for k in ("request","response","negative","feature_ack")):
                raise ValueError("acquisition byte mismatch")
            if r["observations"]!=r["count"] or b["violations"] or b["pending"]:
                raise ValueError("incomplete block")
            buckets[r["mode"]+" "+r["policy"]].append(r)
    summary = {}
    for name,group in buckets.items():
        def total(*keys):
            return sum(r["costs"].get(k,0) for k in keys for r in group)
        requests = total("requests")
        control = total("REGISTER","REGISTER_ACK","HEARTBEAT","HEARTBEAT_ACK","DISCONNECT")
        hits = sum(r["cache"]["hits"] for r in group)
        misses = sum(r["cache"]["misses"] for r in group)
        count = sum(r["observations"] for r in group)
        summary[name] = dict(observations=count,service=sum(r["service"] for r in group),
                             telemetry=total("bytes"), control=control, noncontrol=total("bytes")-control,
                             summary=total("OBSERVATION_SUMMARY"),framing=total("framing"),
                             acquisition=sum(r["budget"]["used"] for r in group),
                             utilization=sum(r["budget"]["used"] for r in group)/sum(r["budget"]["limit"] for r in group),
                             groups=total("groups") if name.startswith("D ") else count*5,
                             available=count*5,requests=requests,
                             mean_latency_ms=total("latency_ms")/requests if requests else None,
                             estimate_mae=total("absolute_error")/requests if requests else None,
                             hits=hits,misses=misses,expired=sum(r["cache"]["expired"] for r in group),
                             cpu=mean(r["cpu"] for r in group),mib=mean(r["mib"] for r in group))
    return summary


if __name__=="__main__":
    save(OUT/"summary.json",compare(read(OUT/"results.json")))
