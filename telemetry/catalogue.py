import time
from collections import OrderedDict
from datetime import datetime

from .events import serialize, sizes, require

GROUPS = ("connection","session","temporal","protocol","errors","resources")
PHASES = ("start","during","during","during","end","unavailable")


def catalogue(summary):
    return {name: dict(group=name, version=1, observation=summary["event_id"],
                       observed=summary["start"], available_at=summary["ready"] if n else None,
                       status="available" if n else "unavailable", bytes=n,
                       expires=summary["expires"], dependencies=[],
                       reason=None if n else "not_instrumented", earliest=phase)
            for name,phase,n in zip(GROUPS,PHASES,summary["sizes"],strict=True)}


class Cache:
    def __init__(self, capacity=128, limit=524288, ttl=60):
        require(1 <= capacity <= 1024 and 1 <= limit <= 4194304 and 0 < ttl <= 3600)
        self.capacity, self.limit, self.ttl = capacity,limit,ttl
        self.data = OrderedDict()
        self.requests = OrderedDict()
        self.bytes = self.hits = self.misses = self.evictions = self.expired = self.repeats = 0

    def trim(self):
        while self.data:
            _, (deadline,raw,_) = next(iter(self.data.items()))
            if deadline <= time.monotonic():
                self.expired += 1
            elif len(self.data) > self.capacity or self.bytes > self.limit:
                self.evictions += 1
            else:
                break
            self.data.popitem(last=False)
            self.bytes -= len(raw)

    def add(self, event):
        self.trim()
        key = event["event_id"]
        if key in self.data:
            return self.data[key][2]
        now = time.time()
        lengths = sizes(event)
        summary = dict(event_id=key, start=datetime.fromisoformat(event["timestamp_utc"]).timestamp(),
                       ready=now, expires=now+self.ttl, sizes=[lengths[g] if event["groups"][g] is not None
                                                             else 0 for g in GROUPS])
        raw = serialize(event)
        self.data[key] = (time.monotonic()+self.ttl,raw,summary)
        self.bytes += len(raw)
        self.trim()
        return summary

    def lookup(self,key):
        import json
        self.trim()
        if key not in self.data:
            self.misses += 1
            return None
        self.hits += 1
        return json.loads(self.data[key][1])

    def answer(self, request):
        key, groups, token = request["id"], request["groups"], request["rid"]
        require(isinstance(groups,list) and 0 < len(groups) <= 6 and all(g in GROUPS for g in groups))
        require(isinstance(token,str) and len(token)==32 and isinstance(key,str) and len(key)==32)
        if token in self.requests:
            require(self.requests[token] == (key, groups))
            self.repeats += 1
        self.requests[token] = (key, groups)
        if len(self.requests) > 128:
            self.requests.popitem(last=False)
        e = self.lookup(key)
        values = {g:e["groups"][g] for g in groups if e and e["groups"][g] is not None}
        kind = "FEATURE_RESPONSE" if values else ("FEATURE_EXPIRED" if not e else "FEATURE_UNAVAILABLE")
        return kind, dict(id=key,rid=token,values=values,missing=[g for g in groups if g not in values])

    def metrics(self):
        self.trim()
        return dict(entries=len(self.data), bytes=self.bytes, hits=self.hits, misses=self.misses,
                    evictions=self.evictions, expired=self.expired, repeats=self.repeats)
