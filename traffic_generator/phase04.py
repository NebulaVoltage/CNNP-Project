"""Sequential paired trials using the existing allowlisted workload process."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

from telemetry.policies import POLICIES
from .config import schedule
from .experiment import state, delta, samples, cmd, NAMES, cancel, ROOT
from .scope import scope
from .store import read, save, lines

OUTPUT = Path("datasets/phase04")
MODES = [(m,"FULL") for m in "ABC"]+[("D",p) for p in POLICIES]


def preflight():
    net = json.loads(cmd("docker","network","inspect","spectre-network"))[0]
    if not net["Internal"] or {x["Name"] for x in net["Containers"].values()} != set(NAMES):
        raise RuntimeError("network")
    for o in json.loads(cmd("docker","inspect",*NAMES)):
        if (set(o["NetworkSettings"]["Networks"]) != {"spectre-network"} or o["NetworkSettings"]["Ports"]
                or o["State"]["Health"]["Status"]!="healthy" or o["HostConfig"]["Privileged"]
                or o["Config"]["User"]!="10001:10001"):
            raise RuntimeError("lab health or isolation")


def trial(mode,policy,seed,count,budget=None):
    cfg = read(Path("experiments/configs/smoke.json"))
    cfg.update(seed=seed,max_requests=count,duration=30,warmup=0)
    plan = schedule(cfg)
    name = "trial-"+uuid.uuid4().hex[:16]
    d = OUTPUT/name
    d.mkdir(parents=True)
    budget = budget if budget is not None else dict(global_bytes=50000)
    save(d/"config.json",dict(profile=cfg,mode=mode,policy=policy,budget=budget))
    resources = []
    with scope(state,name,mode=mode,policy=policy,seed=seed,budget=budget) as journal:
        before = state()
        with (d/"execution.jsonl").open("wb") as f, ThreadPoolExecutor(1) as pool:
            proc = subprocess.Popen(["docker","exec","spectre-traffic","python","-u","-m",
                                     "traffic_generator.runner",json.dumps(cfg)],stdout=f)
            while proc.poll() is None:
                future = pool.submit(samples)
                current = state()
                sample = future.result()
                resources.append(sample)
                if (current["online"]!=5 or current["adaptive"]["storage_error"] or
                        any(cpu>33 or ram>80 for cpu,ram in sample["nodes"].values())):
                    cancel()
                    proc.wait(timeout=10)
                    raise RuntimeError("trial resource guard")
            if proc.returncode:
                raise RuntimeError("workload process")
        time.sleep(3.5)
        after = state()
        records = lines(journal)
        truth = lines(d/"execution.jsonl")
        save(d/"samples.json",resources)
        save(d/"before.json",before)
        save(d/"after.json",after)
        a = after["adaptive"]
        cost = Counter(a["counters"])
        cost.subtract(before["adaptive"]["counters"])
        diff = delta(before,after)
        if (len(records)!=len(plan) or len(truth)!=len(plan) or len({r["event_id"] for r in records})!=len(plan)
                or any(r["status"]!="completed" for r in truth) or diff["events"]!=len(plan)
                or diff["dropped"] or diff["reconnects"] or a["budget"]["violations"]
                or a["budget"]["pending"] or a["scope"]!=name
                or cost["bytes"]!=diff["framed_rx"]+diff["framed_tx"]
                or diff["service_rx"]!=sum(r["sent"] for r in truth)
                or diff["service_tx"]!=sum(r["received"] for r in truth)):
            raise RuntimeError("reconciliation "+str((len(records),diff,a)))
        if mode=="D":
            for r in records:
                if policy=="FULL" and budget["global_bytes"]>=50000 and len(r["acquired"])!=5:
                    raise ValueError("incomplete acquisition")
                if set(r["summary"])!={"event_id","start","ready","expires","sizes"}:
                    raise ValueError("summary")
                if set(r["acquired"])-set(r.get("request",{}).get("groups",[])):
                    raise ValueError("overdisclosure")
                if policy=="SUMMARY_ONLY" and r["acquired"]:
                    raise ValueError("unexpected values")
        def cache_change(k):
            return sum(v[k]-before["adaptive"]["cache"][i][k] for i,v in a["cache"].items())
        result = dict(mode=mode,policy=policy,seed=seed,count=count,observations=len(records),
                      schedule=hashlib.sha256(json.dumps(plan).encode()).hexdigest(),
                      costs=dict(cost),budget=a["budget"],service=diff["service_rx"]+diff["service_tx"],
                      cache={k:cache_change(k) for k in ("hits","misses","evictions","expired")},
                      cpu=sum(r["cpu"] for r in resources)/len(resources),
                      mib=sum(r["mib"] for r in resources)/len(resources))
        save(d/"result.json",result)
        print(mode,policy,seed,count,cost["bytes"],a["budget"]["used"],flush=True)
        return result


def main(stage):
    preflight()
    ROOT.mkdir(exist_ok=True)
    lock = ROOT/"active"
    lock.touch(exist_ok=False)
    try:
        if stage=="smoke":
            trial("D","FIXED_SUBSET",31,8)
            trial("C","FULL",31,8)
            trial("D","FULL",31,8,dict(global_bytes=100))
        elif stage=="matrix":
            rows = []
            for seed in (31,47,83,31):
                for mode,policy in MODES:
                    rows.append(trial(mode,policy,seed,20))
            dest = Path("benchmarks/phase04")
            dest.mkdir(parents=True,exist_ok=True)
            save(dest/"results.json",rows)
        else:
            raise ValueError(stage)
    finally:
        lock.unlink()


if __name__=="__main__":
    main(sys.argv[1])
