"""Windows host controller. Networking is confined to the lab containers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import platform
import subprocess
import sys
import time
import uuid

from .audit import audit
from .scope import scope
from .config import schedule
from .ground_truth import correlate
from .store import Sink, digest, lines, read, save, verify

ROOT = Path("datasets/raw")
NAMES = ["spectre-"+x for x in "central traffic http ssh ftp tcp udp".split()]


def cmd(*args):
    return subprocess.check_output(args, timeout=20, text=True).strip()


def central(path):
    return cmd("docker","exec","spectre-central","cat","/tmp/"+path)


def state():
    return json.loads(central("state.json"))


def snapshot():
    return [json.loads(x) for x in central("events.jsonl").splitlines()]


def samples():
    raw = cmd("docker","stats","--no-stream","--format","{{.Name}} {{.CPUPerc}} {{.MemUsage}}",*NAMES)
    values = {}
    for line in raw.splitlines():
        name, cpu, mem, *_ = line.split()
        values[name] = [float(cpu[:-1]), float(mem.removesuffix("MiB"))]
    if set(values) != set(NAMES):
        raise RuntimeError("missing containers")
    return dict(time=time.time(), cpu=sum(x[0] for x in values.values()),
                mib=sum(x[1] for x in values.values()), nodes=values)


def delta(start, end):
    keys = "events event_payload event_body framing_rx framing_tx control_body ack_bytes framed_rx framed_tx reconnects".split()
    totals = {k:sum(end["nodes"][i][k]-v[k] for i,v in start["nodes"].items()) for k in keys}
    for k in ("service_rx","service_tx","dropped"):
        totals[k] = sum(end["nodes"][i]["stats"][k]-v["stats"][k] for i,v in start["nodes"].items())
    totals["total"] = sum(totals[k] for k in ("service_rx","service_tx","framed_rx","framed_tx"))
    return totals


def cancel():
    cmd("docker","exec","spectre-traffic","touch","/tmp/cancel")


def execute(c):
    plan = schedule(c)
    net = json.loads(cmd("docker","network","inspect","spectre-network"))[0]
    if not net["Internal"] or {x["Name"] for x in net["Containers"].values()} != set(NAMES):
        raise RuntimeError("unexpected network")
    deadline = time.monotonic()+25
    while True:
        pending = []
        for obj in json.loads(cmd("docker","inspect",*NAMES)):
            if (set(obj["NetworkSettings"]["Networks"]) != {"spectre-network"}
                    or obj["NetworkSettings"]["Ports"] or obj["HostConfig"]["Privileged"]
                    or obj["Config"]["User"] != "10001:10001"):
                raise RuntimeError("unsafe lab configuration: "+obj["Name"])
            if obj["State"]["Health"]["Status"] != "healthy" or obj["State"]["Paused"]:
                pending.append(obj["Name"])
        if not pending:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError("lab not ready: "+str(pending))
        time.sleep(1)
    run_id = c["name"]+"-"+uuid.uuid4().hex[:12]
    d = ROOT/run_id
    d.mkdir(parents=True)
    print(run_id, flush=True)
    path = d/"experiment_manifest.json"
    anomalies = []
    info = dict(config=c, seed=c["seed"], experiment_id=run_id, started=time.time(), status="running",
                python=platform.python_version(), docker=cmd("docker","--version"),
                git=cmd("git","rev-parse","HEAD"), anomalies=anomalies)
    save(path,info)
    resources = []
    proc = None
    owner = scope(state,run_id,limit=c["max_bytes"])
    journal = None
    try:
        cmd("docker","exec","spectre-traffic","python","-c","import pathlib; pathlib.Path('/tmp/cancel').unlink(missing_ok=True)")
        save(d/"schedule.json",plan)
        journal = owner.__enter__()
        start = state()
        sink = Sink(d,c["max_bytes"],[])
        with (d/"execution_log.jsonl").open("wb") as log, ThreadPoolExecutor(1) as pool:
            proc = subprocess.Popen(["docker","exec","spectre-traffic","python","-u","-m",
                                     "traffic_generator.runner",json.dumps(c)],stdout=log)
            while proc.poll() is None:
                future = pool.submit(samples)
                # Central commits directly to the scoped journal.
                sample = future.result()
                resources.append(sample)
                current = state()
                diff = delta(start,current)
                if (current["online"] != 5 or diff["reconnects"] or diff["dropped"]
                        or any(cpu > 33 or mem > 80 for cpu,mem in sample["nodes"].values())
                        or current["adaptive"]["storage_error"] or current["adaptive"]["scope"] != run_id):
                    raise RuntimeError("resource or collection guard")
            if proc.returncode:
                raise RuntimeError("runner failed")
        time.sleep(c["cooldown"])
        for _ in range(5):
            end = state()
            sink.ingest(lines(journal))
            metrics = delta(start,end)
            if metrics["events"] == len(sink.seen) and not any(n["stats"]["buffered"] for n in end["nodes"].values()):
                break
            time.sleep(1)
        rows = lines(d/"execution_log.jsonl")
        events = lines(sink.path)
        report = correlate(rows,events)
        report.update(duplicates=sink.duplicates, unrecorded=metrics["events"]-len(events))
        save(d/"correlation_report.json",report)
        save(d/"telemetry_metrics.json",metrics)
        with (d/"ground_truth.jsonl").open("w") as out:
            for r in rows:
                print(json.dumps(dict(r,experiment_id=run_id, seed=c["seed"], profile=c["name"])),file=out)
        if len(rows) != len(plan):
            anomalies.append("incomplete schedule")
        if (any(r["status"] != "completed" or r["correlation"] != "matched" for r in rows)
                or report["unmatched_events"] or report["unrecorded"] or sink.duplicates
                or metrics["dropped"] or metrics["reconnects"]
                or sum(r["sent"] for r in rows) != metrics["service_rx"]
                or sum(r["received"] for r in rows) != metrics["service_tx"]):
            anomalies.append("reconciliation failed")
        info["status"] = "incomplete" if anomalies else "complete"
    except BaseException as exc:
        info["status"] = "failed"
        anomalies.append(str(exc))
        if proc and proc.poll() is None:
            cancel()
            proc.wait(timeout=12)
        raise
    finally:
        if journal is not None:
            owner.__exit__(None,None,None)
        save(d/"resource_metrics.json", resources)
        info.update(ended=time.time(), checksums={p.name:digest(p) for p in d.iterdir() if p != path})
        for key, file in (("interactions","execution_log.jsonl"),("observations","observations.jsonl")):
            if (d/file).exists():
                info[key] = len((d/file).read_bytes().splitlines())
        save(path,info)
    verify(d)
    print(info["status"], info["interactions"], info["observations"])


def main(action, seed=None):
    ROOT.mkdir(parents=True,exist_ok=True)
    lock = ROOT/"active"
    if action == "cancel":
        if lock.exists():
            cancel()
    elif action in ("list","validate","status"):
        for p in ROOT.glob("*/experiment_manifest.json"):
            m = read(p)
            if action == "validate" and m["status"] == "complete":
                audit(p.parent)
            if action != "status" or m["status"] == "running":
                print(p.parent.name,m["status"],m.get("interactions"))
    elif action in ("smoke","standard","extended"):
        c = read(Path("experiments/configs")/(action+".json"))
        if seed is not None:
            c["seed"] = int(seed)
        lock.touch(exist_ok=False)
        try:
            execute(c)
        finally:
            lock.unlink()
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(*sys.argv[1:])
