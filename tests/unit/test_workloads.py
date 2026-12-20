import asyncio
from datetime import datetime
from pathlib import Path

import pytest

from traffic_generator.config import schedule
from traffic_generator.ground_truth import correlate, features
from traffic_generator.runner import run
from traffic_generator.store import Sink, digest, lines, read, save, verify

CONFIG = read(Path("experiments/configs/smoke.json"))
SAMPLE = lines(Path("docs/sample.jsonl"))[0]


@pytest.mark.parametrize("update", [
    {"services":["127.0.0.1"]}, {"services":["example.com"]}, {"port":"1-100"},
    {"services":["http:8081"]}, {"rate":6}, {"concurrency":5}, {"duration":-1},
    {"output":"../"}, {"seed":True}, {"families":["unknown"]}])
def test_restrictions(update):
    with pytest.raises(ValueError):
        schedule(CONFIG | update)


@pytest.mark.parametrize("profile", ["smoke", "standard", "extended"])
def test_shipped_profiles(profile):
    c = read(Path("experiments/configs")/(profile+".json"))
    assert len(schedule(c)) == c["max_requests"]


def test_dispatch_caps(monkeypatch):
    from traffic_generator import runner
    starts = []
    active = set()

    async def observe(item):
        active.add(item["index"])
        starts.append((asyncio.get_running_loop().time(), len(active)))
        await asyncio.sleep(.32)
        active.remove(item["index"])

    monkeypatch.setattr(runner, "interact", observe)
    asyncio.run(run(CONFIG | {"warmup":0, "concurrency":1,"max_requests":3}, lambda:False))
    assert len(starts) == 3 and max(n for _,n in starts) == 1
    assert min(b[0]-a[0] for a,b in zip(starts,starts[1:])) >= .2


def test_plan():
    plan = schedule(CONFIG)
    assert plan == schedule(CONFIG) != schedule(CONFIG | {"seed":47})
    assert len(plan) == 20
    assert len({(r["family"],r["service"]) for r in plan}) == 20
    assert min(b["offset_ms"]-a["offset_ms"] for a,b in zip(plan, plan[1:])) >= 200


def test_cancel_before_connect(capsys):
    asyncio.run(run(CONFIG | {"warmup":0}, lambda:True))
    assert not capsys.readouterr().out


def test_matching():
    event = SAMPLE
    start = datetime.fromisoformat(event["timestamp_utc"]).timestamp()
    r = dict(started=start, ended=start+.1, expected_events=1,
             local=event["source_endpoint"], target=event["destination_endpoint"],
             service=event["service_type"])
    assert correlate([r], [event])["counts"] == {"matched":1}
    assert correlate([r,dict(r)], [event])["counts"] == {"ambiguous":2}
    assert correlate([r], [])["counts"] == {"missing":1}
    assert correlate([r | {"local":None}], [event])["unmatched_events"]
    assert correlate([r | {"expected_events":2}], [event, event | {"event_id":"b"*32}])["counts"] == {"matched":1}


def test_projection():
    assert set(features(SAMPLE)) == {"duration","rx","tx","valid","sizes","gaps","protocol","reason"}
    with pytest.raises(ValueError):
        features(SAMPLE, "start")
    with pytest.raises(ValueError):
        features(SAMPLE | {"label":"routine"})


def test_storage(tmp_path):
    sink = Sink(tmp_path,4096,[])
    sink.ingest([SAMPLE,SAMPLE])
    sink.ingest([SAMPLE])
    assert sink.duplicates == 1 and lines(sink.path) == [SAMPLE]
    sink.limit = 10
    with pytest.raises(OSError):
        sink.ingest([SAMPLE | {"event_id":"x"}])
    truth = tmp_path/"ground_truth.jsonl"
    truth.write_text('{"matches":["'+SAMPLE["event_id"]+'"]}')
    save(tmp_path/"experiment_manifest.json",dict(status="complete",interactions=1,observations=1,
         checksums={sink.path.name:digest(sink.path)}))
    verify(tmp_path)
    sink.path.write_bytes(b"")
    with pytest.raises(ValueError):
        verify(tmp_path)
