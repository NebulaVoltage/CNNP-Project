import random
from telemetry.events import PORTS

FAMILIES = ("routine", "bursty", "irregular", "invalid")
LIMITS = dict(version=(1,1), seed=(0,2**32-1), duration=(1,600),
              max_requests=(1,500), concurrency=(1,4), rate=(1,5),
              jitter_ms=(0,500), burst_size=(2,6), pause_ms=(100,1500),
              session_lines=(1,4), warmup=(0,10), cooldown=(1,15),
              max_bytes=(4096,8388608))


def validate(c):
    if set(c) != set(LIMITS) | {"name","families","services","output"}:
        raise ValueError("unexpected configuration keys")
    for k,(low,high) in LIMITS.items():
        if type(c[k]) is not int or not low <= c[k] <= high:
            raise ValueError(k)
    for k, allowed in (("services", PORTS), ("families", FAMILIES+("mixed",))):
        if not isinstance(c[k], list) or not c[k] or any(type(x) is not str or x not in allowed for x in c[k]):
            raise ValueError(k)
    if c["name"] not in ("smoke","standard","extended") or c["output"] != "datasets/raw":
        raise ValueError("profile")


def schedule(c):
    validate(c)
    rng = random.Random(c["seed"])
    families = FAMILIES if "mixed" in c["families"] else c["families"]
    deck = []
    result = []
    at = 0
    while len(result) < c["max_requests"] and at < 1000*c["duration"]:
        if not deck:
            blocks = []
            for family in families:
                services = c["services"].copy()
                rng.shuffle(services)
                blocks.append([(family,s) for s in services])
            rng.shuffle(blocks)
            deck = [pair for block in blocks for pair in block]
        family, service = deck.pop()
        lines = rng.randint(1,c["session_lines"]) if family == "irregular" else 1
        result.append(dict(index=len(result), offset_ms=at, family=family, service=service, lines=lines))
        at += (999+c["rate"])//c["rate"]
        if family == "irregular":
            at += rng.randint(0,c["jitter_ms"])
        elif family == "bursty":
            if sum(x["family"] == family for x in result) % c["burst_size"] == 0:
                at += c["pause_ms"]
        else:
            at += c["jitter_ms"]//2
    return result
