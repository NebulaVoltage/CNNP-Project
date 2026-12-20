from collections import deque
from dataclasses import dataclass, field
import time

from .metrics import log


@dataclass
class Node:
    service: str
    ip: str
    registered: float = field(default_factory=time.time)
    heartbeat: float | None = None
    tick: float = field(default_factory=time.monotonic)
    state: str = "CONNECTING"
    seq: int = -1
    rx: int = 0
    tx: int = 0
    body_rx: int = 0
    framed_rx: int = 0
    framed_tx: int = 0
    reconnects: int = 0
    recent: deque = field(default_factory=lambda: deque(maxlen=128))
    events: int = 0
    event_body: int = 0
    event_payload: int = 0
    ack_bytes: int = 0
    group_sizes: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    writer: object = None

    def transition(self, state):
        if self.state != state:
            log("transition", service=self.service, ip=self.ip, old=self.state, state=state)
            self.state = state

    def accept(self, m, size):
        if m["sequence_number"] <= self.seq or m["message_id"] in self.recent:
            raise ValueError("replay")
        if "stats" in m["payload"]:
            from .events import check_stats
            check_stats(m["payload"]["stats"])
            self.stats = m["payload"]["stats"]
        self.recent.append(m["message_id"])
        self.seq = m["sequence_number"]
        self.rx += 1
        self.body_rx += size - 4
        self.framed_rx += size
        if m["message_type"] == "HEARTBEAT":
            self.heartbeat = time.time()
            self.tick = time.monotonic()
            self.transition("ONLINE")

    def expire(self, now, timeout):
        age = now - self.tick
        if self.state == "OFFLINE":
            return
        if age >= timeout:
            self.transition("OFFLINE")
            self.writer.close()
        elif age >= timeout * 2 / 3 and self.state == "ONLINE":
            self.transition("STALE")

    def view(self, now):
        result = {k: v for k, v in vars(self).items() if k not in ("writer", "recent", "tick")}
        result.update(control_body=self.body_rx-self.event_body, framing_rx=self.rx*4,
                      framing_tx=self.tx*4, control_tx=self.framed_tx-self.ack_bytes)
        result["age"] = round(now - self.tick, 2) if self.heartbeat else None
        return result


class Registry(dict):
    def register(self, m, size, writer):
        key = m["node_id"]
        service = m["payload"].get("service")
        if m["message_type"] != "REGISTER" or service not in ("http", "ssh", "ftp", "tcp", "udp"):
            raise ValueError("registration")
        if "stats" in m["payload"]:
            from .events import check_stats
            check_stats(m["payload"]["stats"])
        ip = writer.get_extra_info("peername")[0]
        node = self.get(key)
        if node:
            if node.service != service or m["message_id"] in node.recent:
                raise ValueError("conflict")
            node.writer.close()
            node.transition("CONNECTING")
            node.reconnects += 1
            node.ip, node.seq, node.heartbeat = ip, -1, None
            node.registered, node.tick = time.time(), time.monotonic()
        elif len(self) >= 64:
            raise ValueError("capacity")
        else:
            self[key] = node = Node(service, ip)
        node.writer = writer
        node.accept(m, size)
        return node
