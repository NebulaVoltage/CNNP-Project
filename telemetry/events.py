"""Event v1. All mutations run on the owning asyncio loop."""
import asyncio
from collections import deque
from datetime import datetime
import ipaddress
import json
import re
import time

PORTS = dict(http=8080, ssh=2222, ftp=2121, tcp=9000, udp=9001)
ORIGIN = time.monotonic_ns()
FIELDS = set("""schema_version event_id node_id service_type session_id event_type
timestamp_utc monotonic_elapsed_ns source_endpoint destination_endpoint bytes_received
bytes_transmitted duration_ms protocol_valid response_category error_category groups""".split())
STATS = "active completed requests service_rx service_tx buffered dropped invalid".split()


def serialize(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()


def sizes(event):
    return {name: len(serialize(value)) for name, value in event["groups"].items()}


def require(ok):
    if not ok:
        raise ValueError("event schema")


def number(n):
    return type(n) is int and 0 <= n < 2**63


def check_stats(stats):
    require(isinstance(stats, dict) and set(stats) == set(STATS + ["listener", "oldest_ms"]))
    require(all(number(stats[k]) for k in STATS))
    require(type(stats["listener"]) is bool)
    require(stats["oldest_ms"] is None or number(stats["oldest_ms"]))


def validate_event(e, node, service):
    require(isinstance(e, dict) and set(e) == FIELDS and len(serialize(e)) <= 4096)
    require(e["node_id"] == node and e["service_type"] == service)
    require(number(e["schema_version"]) and e["schema_version"] == 1)
    for k in ("event_id", "session_id"):
        require(isinstance(e[k], str) and re.fullmatch("[a-f0-9]{32}", e[k]))
    for k in ("source_endpoint", "destination_endpoint"):
        ep = e[k]
        require(isinstance(ep, list) and len(ep) == 2 and isinstance(ep[0], str))
        ipaddress.IPv4Address(ep[0])
        require(number(ep[1]) and ep[1] <= 65535)
    require(e["destination_endpoint"][1] == PORTS[service])
    require(isinstance(e["timestamp_utc"], str) and e["timestamp_utc"].endswith("+00:00"))
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{6})?\+00:00", e["timestamp_utc"], re.ASCII))
    datetime.fromisoformat(e["timestamp_utc"])
    require(e["event_type"] == ("datagram" if service == "udp" else "session_end"))
    require(all(number(e[k]) for k in ("monotonic_elapsed_ns", "bytes_received", "bytes_transmitted")))
    require(type(e["duration_ms"]) in (int, float) and 0 <= e["duration_ms"] < 1e9)
    require(type(e["protocol_valid"]) is bool)
    require(e["error_category"] in (None, "invalid", "timeout", "io", "limit", "internal"))
    require(e["response_category"] in (None, "200", "400", "banner", "220", "200-ftp", "215", "221", "502", "ack"))
    require(e["protocol_valid"] == (e["error_category"] is None))
    g = e["groups"]
    require(isinstance(g, dict) and set(g) == {"connection","session","temporal","protocol","errors","resources"})
    require(g["connection"] == {"transport": "udp" if service == "udp" else "tcp"})
    require(g["resources"] is None)
    for name, keys in (("session", {"sizes","count"}), ("temporal", {"gaps_ns"}),
                       ("errors", {"reason","invalid","dropped"})):
        require(isinstance(g[name], dict) and set(g[name]) == keys)
    for a in (g["session"]["sizes"], g["temporal"]["gaps_ns"]):
        require(isinstance(a, list) and len(a) <= 16 and all(number(n) for n in a))
    err = g["errors"]
    require(number(g["session"]["count"]) and number(err["invalid"]) and number(err["dropped"]))
    require(err["reason"] in ("complete","quit","eof","timeout","limit","invalid","io","internal"))
    lengths = g["session"]["sizes"]
    require(sum(lengths) <= e["bytes_received"])
    if service == "udp":
        require(lengths == [e["bytes_received"]] and e["bytes_transmitted"] == 0)
    else:
        require(g["session"]["count"] == len(lengths))
        require(len(g["temporal"]["gaps_ns"]) == max(0, len(lengths)-1))
    p = g["protocol"]
    require(isinstance(p, dict))
    if service == "http":
        require(set(p) == {"method","path"} and p["method"] in ("GET","HEAD","other",None)
                and p["path"] in ("/","/health","other",None))
    elif service == "ssh":
        require(set(p) == {"version","length"} and p["version"] in (None,"2.0")
                and (p["length"] is None or number(p["length"])))
    elif service == "ftp":
        require(set(p) <= {"NOOP","SYST","QUIT","other"} and all(number(n) for n in p.values()))
    else:
        require(not p)


class Buffer:
    def __init__(self, capacity):
        require(1 <= capacity <= 1024)
        self.items = deque(maxlen=capacity)
        self.ready = asyncio.Event()
        self.dropped = 0

    def offer(self, event):
        if len(self.items) == self.items.maxlen:
            self.dropped += 1
            return
        self.items.append((time.monotonic_ns(), event))
        self.ready.set()

    def group(self, event_id, name):
        return next(serialize(e["groups"][name]) for _, e in self.items if e["event_id"] == event_id)

    def age(self):
        if self.items:
            return (time.monotonic_ns()-self.items[0][0])//1_000_000

    def ack(self):
        self.items.popleft()
        if not self.items:
            self.ready.clear()
