"""Aggregate completed, checksum-verified runs. No raw IDs in published charts."""
from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean, median
from pathlib import Path
import math

from telemetry.events import sizes
from .audit import audit
from .experiment import ROOT
from .store import lines, read, save

OUT = Path("benchmarks/phase03")


def distribution(values):
    v = sorted(values)
    if not v:
        return None
    return dict(n=len(v), minimum=min(v), median=median(v), mean=mean(v),
                p95=v[math.ceil(.95*len(v))-1], maximum=max(v))


def chart(name, title, values):
    width = max(values.values()) or 1
    body = [f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="{90+42*len(values)}">',
            '<rect width="100%" height="100%" fill="#101e30"/>',
            '<g fill="#e1eef8" font-family="Segoe UI, sans-serif" font-size="16">',
            f'<text x="22" y="36" font-size="21">{title}</text>']
    for i,(key,value) in enumerate(values.items()):
        y = 68+42*i
        body.extend([f'<text x="22" y="{y+12}">{key}</text>',
                     f'<rect x="190" y="{y-4}" width="{value/width*430}" height="20" fill="#52d3bd"/>',
                     f'<text x="645" y="{y+12}">{value:.2f}</text>'])
    (OUT/(name+".svg")).write_text("\n".join(body+["</g></svg>"]), encoding="utf8")


def summarize():
    OUT.mkdir(exist_ok=True, parents=True)
    runs = []
    services = Counter()
    families = Counter()
    outcomes = Counter()
    cross = defaultdict(Counter)
    series = defaultdict(list)
    available = Counter()
    totals = Counter()
    excluded = Counter()
    for p in sorted(ROOT.glob("*/experiment_manifest.json"), key=lambda p:read(p)["started"]):
        d = p.parent
        status = read(p)["status"]
        if status != "complete":
            excluded[status] += 1
            continue
        m = audit(d)
        events = lines(d/"observations.jsonl")
        truth = lines(d/"ground_truth.jsonl")
        labels = {k:r["family"] for r in truth for k in r["matches"]}
        resources = read(d/"resource_metrics.json")
        metrics = read(d/"telemetry_metrics.json")
        totals.update(metrics)
        report = read(d/"correlation_report.json")
        totals.update(report["counts"])
        totals["duplicates"] += report["duplicates"]
        totals["unmatched_events"] += len(report["unmatched_events"])
        totals["interactions"] += len(truth)
        starts = sorted(datetime.fromisoformat(e["timestamp_utc"]).timestamp() for e in events)
        gaps = [1000*(b-a) for a,b in zip(starts, starts[1:])]
        series["interarrival_ms"].extend(gaps)
        for e in events:
            service = e["service_type"]
            family = labels[e["event_id"]]
            services[service] += 1
            families[family] += 1
            cross[service][family] += 1
            outcomes[str(e["protocol_valid"])] += 1
            series["duration_ms"].append(e["duration_ms"])
            series[service+"_ms"].append(e["duration_ms"])
            for k in ("bytes_received","bytes_transmitted"):
                series[k].append(e[k])
            for key,size in sizes(e).items():
                series[key+"_bytes"].append(size)
                available[key] += int(e["groups"][key] is not None)
        for k in ("cpu","mib"):
            series[k].extend(r[k] for r in resources)
        runs.append(dict(profile=m["config"]["name"],seed=m["seed"],count=len(truth),
                         schedule=m["checksums"]["schedule.json"], observations=len(events),
                         span_s=starts[-1]-starts[0],mean_gap_ms=mean(gaps) if gaps else None,
                         median_ms=median(e["duration_ms"] for e in events),
                         cpu=mean(r["cpu"] for r in resources),mib=mean(r["mib"] for r in resources),
                         telemetry=metrics["framed_rx"]+metrics["framed_tx"]))
    if not runs:
        raise SystemExit("No completed runs")
    data = dict(runs=runs, excluded=excluded, services=services, families=families,
                service_family=cross,validity=outcomes,available=available,totals=totals,
                distributions={k:distribution(v) for k,v in series.items()},
                match_rate=totals["matched"]/totals["interactions"],
                missing_rate=totals["missing"]/totals["interactions"])
    save(OUT/"summary.json",data)
    chart("families","Matched events by intended behaviour",families)
    chart("duration","Median session duration by service (ms)",
          {k:median(series[k+"_ms"]) for k in services})
    chart("groups","Mean compact JSON size per group (bytes)",
          {k:mean(series[k+"_bytes"]) for k in available})
    print(len(runs),"verified runs,",sum(services.values()),"observations")


if __name__ == "__main__":
    summarize()
