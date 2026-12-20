import json
import os
import subprocess
import time

import pytest

pytestmark = pytest.mark.skipif(os.getenv("SPECTRE_LIVE") != "1", reason="requires running lab")


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def rows():
    return json.loads(docker("exec", "spectre-central", "python", "-m", "telemetry", "status"))["nodes"]


def wait(predicate):
    deadline = time.monotonic()+25
    while time.monotonic() < deadline:
        data = rows()
        if predicate(data):
            return data
        time.sleep(.4)
    pytest.fail(str(data))


def test_topology():
    net, = json.loads(docker("network", "inspect", "spectre-network"))
    assert net["Internal"] and net["Driver"] == "bridge"
    names = ["spectre-"+s for s in "central http ftp udp tcp ssh traffic".split()]
    assert {x["Name"] for x in net["Containers"].values()} == set(names)
    ips = {}
    for c in json.loads(docker("inspect", *names)):
        assert c["State"]["Health"]["Status"] == "healthy"
        assert c["Config"]["User"] == "10001:10001"
        host = c["HostConfig"]
        assert not host["Privileged"] and not host["PortBindings"]
        assert not c["NetworkSettings"]["Ports"]
        assert all("docker.sock" not in str(m) for m in c["Mounts"])
        networks = c["NetworkSettings"]["Networks"]
        assert list(networks) == ["spectre-network"]
        ips[c["Name"][9:]] = networks["spectre-network"]["IPAddress"]
    assert len(set(ips.values())) == 7
    before = wait(lambda d: len(d)==5 and all(n["heartbeat"] for n in d.values()))
    after = wait(lambda d: all(k in d and d[k]["seq"] > v["seq"] for k,v in before.items()))
    assert {n["service"] for n in after.values()} == set(ips)-{"traffic","central"}
    for n in after.values():
        assert n["state"] == "ONLINE" and n["ip"] == ips[n["service"]]
        assert n["framed_rx"] == n["body_rx"]+4*n["rx"]
        assert n["framed_tx"] and n["tx"]


@pytest.mark.parametrize("down,up", [("stop","start"), ("pause","unpause")])
def test_recovery(down, up):
    before = rows()
    key = next(k for k,v in before.items() if v["service"] == "http")
    docker(down, "spectre-http")
    try:
        wait(lambda d: d[key]["state"] == "OFFLINE")
    finally:
        docker(up, "spectre-http")
    after = wait(lambda d: d[key]["state"] == "ONLINE" and d[key]["heartbeat"])
    assert set(after) == set(before) and len(after)==5
    assert after[key]["reconnects"] > before[key]["reconnects"]
