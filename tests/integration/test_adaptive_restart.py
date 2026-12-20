"""Controlled Docker recovery using only the fixed six-exchange check."""
import os
import subprocess
import time
import uuid

import pytest

from traffic_generator.experiment import cmd, state
from traffic_generator.scope import scope
from traffic_generator.store import lines

pytestmark = pytest.mark.skipif(os.getenv("SPECTRE_LIVE")!="1", reason="requires running lab")


def settled(name, count):
    deadline = time.monotonic()+35
    while time.monotonic()<deadline:
        try:
            data = state()
        except (ValueError, OSError, subprocess.CalledProcessError):
            time.sleep(.5)
            continue
        a = data["adaptive"]
        if (data["online"]==5 and a["scope"]==name and a["durable"]==count
                and len(a["cache"])==5 and all(v["mode"]=="D" for v in a["cache"].values())
                and not a["budget"]["pending"]):
            return a
        time.sleep(.5)
    pytest.fail("scope failed to settle")


def check():
    cmd("docker","exec","spectre-traffic","python","check.py")


def test_selective_restart():
    name = "restart-"+uuid.uuid4().hex
    with scope(state,name,mode="D",policy="FIXED_SUBSET") as journal:
        check()
        first = settled(name,6)
        assert first["counters"]["groups"]==12
        prefix = journal.read_bytes()
        cmd("docker","restart","spectre-central")
        time.sleep(1)
        settled(name,6)
        assert journal.read_bytes()==prefix
        check()
        settled(name,12)
        rows = lines(journal)
        assert len({r["event_id"] for r in rows})==12
        for record in rows:
            assert set(record["acquired"])=={"session","temporal"}
            assert "protocol" in record["unrequested"]
            assert set(record["response"]["values"])==set(record["acquired"])
            assert "groups" not in record["summary"]
    time.sleep(4)
