from abc import ABC, abstractmethod
from collections import Counter, deque
from dataclasses import dataclass
import random
import statistics
import time

from .catalogue import GROUPS, catalogue
from .events import require

POLICIES = ("FULL","SUMMARY_ONLY","FIXED_SUBSET","RANDOM_BUDGETED","LOWEST_COST_FIRST")


class Budget:
    """Atomic methods on the central event loop. No await between check and reserve."""
    def __init__(self, global_bytes=1000000, node_bytes=250000, observation_bytes=8192,
                 window_bytes=50000, seconds=1, outstanding=5, total=None):
        self.limits = (global_bytes,node_bytes,observation_bytes,window_bytes)
        require(all(type(n) is int and n >= 0 for n in self.limits))
        require(seconds > 0 and 0 < outstanding <= 64)
        self.seconds, self.outstanding, self.total = seconds,outstanding,total
        self.pending = {}
        self.used = Counter()
        self.window = deque()
        self.denied = self.violations = self.control = 0

    def remaining(self, node, key):
        while self.window and self.window[0][0] <= time.monotonic()-self.seconds:
            self.window.popleft()
        held = list(self.pending.values())
        a,b,c,d = self.limits
        free = a-self.used["all"]-sum(n for _,_,n in held)
        if self.total is not None:
            free = min(free, self.total-self.control-self.used["all"]-sum(n for _,_,n in held))
        return max(0,min(free,b-self.used["node",node]-sum(n for i,_,n in held if i==node),
                         c-self.used["obs",key]-sum(n for _,i,n in held if i==key),
                         d-sum(n for _,n in self.window)-sum(n for _,_,n in held)))

    def reserve(self, token,node,key,cap):
        if (token in self.pending or len(self.pending)>=self.outstanding
                or not 0 < cap <= self.remaining(node,key)):
            self.denied += 1
            return False
        self.pending[token] = (node,key,cap)
        return True

    def settle(self,token,actual):
        node,key,cap = self.pending.pop(token)
        self.violations += int(actual>cap)
        for k in ("all",("node",node),("obs",key)):
            self.used[k] += actual
        self.window.append((time.monotonic(),actual))

    def metrics(self):
        return dict(limit=self.limits[0],used=self.used["all"], pending=len(self.pending),
                    reserved=sum(n for _,_,n in self.pending.values()),denied=self.denied,
                    violations=self.violations, total_limit=self.total,
                    infeasible=self.total is not None and self.control+self.used["all"]>self.total)


@dataclass(frozen=True)
class View:
    acquired: dict
    metadata: dict
    costs: dict
    remaining: int
    age: float
    pending: tuple
    online: bool


class Policy(ABC):
    @abstractmethod
    def choose(self, view: View):
        """Return a list of group IDs or stop with an empty list."""


class Static(Policy):
    def __init__(self,name,seed):
        require(name in POLICIES)
        self.name = name
        self.rng = random.Random(seed)

    def choose(self,v):
        options = [g for g in GROUPS if g in v.costs and g not in v.acquired and g not in v.pending]
        if not v.online or not options or self.name=="SUMMARY_ONLY":
            return []
        if self.name=="FIXED_SUBSET":
            return [g for g in ("session","temporal") if g in options]
        if self.name=="LOWEST_COST_FIRST":
            return [min(options,key=v.costs.get)]
        if self.name=="RANDOM_BUDGETED":
            self.rng.shuffle(options)
            return options[:self.rng.randint(1,len(options))]
        return options


def trailing(records, end, width):
    require(width > 0)
    times = sorted(r["summary"]["start"] for r in records
                   if r["received"] <= end and r["summary"]["ready"] <= end
                   and end-width <= r["summary"]["start"] <= end)
    gaps = [b-a for a,b in zip(times,times[1:])]
    return dict(start=end-width,end=end,available_at=end,count=len(times),
                mean_gap=statistics.mean(gaps) if gaps else None,
                variance=statistics.pvariance(gaps) if gaps else None)
