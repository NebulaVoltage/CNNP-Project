# Architecture

Phase 4 adds [negotiated selection, packing and batching](ADAPTIVE_TELEMETRY.md) and a [durable journal](PERSISTENCE_AND_RECOVERY.md). The following topology describes the original full-event path. The 256-record window now serves live inspection only.

```text
PowerShell -> Compose exec -> central /tmp/state.json
                               ^
spectre-network (internal)     | atomic snapshot every 250 ms
http --+
ssh ---+
ftp ---+-- persistent TCP --> central:9020 -> asyncio handler per socket
tcp ---+       Docker DNS                       |
udp ---+                                        v
traffic (on demand)                            in-memory registry
```

All names have a spectre- container prefix. Each node owns an independent [listener](HONEYPOT_SERVICES.md) and telemetry task. The data path is traffic → service → bounded FIFO → EVENT → central rolling JSONL store → EVENT_ACK. Even udp uses TCP for telemetry. Docker assigns addresses dynamically. Clients resolve central on each connection. A shared image keeps transport behavior identical. The shared image includes telemetry, handlers and the fixed lab check.

## Socket lifecycle

```text
connect -> REGISTER -> CONNECTING -> REGISTER_ACK -> ONLINE
ONLINE -> missed beats (4 s) -> STALE -> heartbeat -> ONLINE
STALE -> timeout (6 s total) -> OFFLINE -> new REGISTER
any active socket -> DISCONNECT / EOF / error -> OFFLINE
```

A single event loop replaces the previous writer without awaiting during registration. Only the owning writer may retire a session. A fresh registration for the same ID and service resets sequence and heartbeat time while retaining totals. The registry retains up to 64 identities until central exits. Peer IP comes from the socket. Unix times are for display. Monotonic elapsed time since registration or the latest heartbeat controls expiry.

Connect and ACK deadlines are 4 s, initial frame 5 s and drain 3 s. Client retries use jitter between half and all of a doubling delay starting at 0.5 s and capped at 16 s. A successful heartbeat resets it. SIGTERM stops retry waits, requests DISCONNECT on active clients and closes server sessions. EOF also retires a node.

Atomic local snapshots avoid a management listener. Health probes check freshness of server snapshots or client ACKs. The idle probe checks PID 1’s command. Health failure alone does not trigger Docker restart. Unless-stopped covers process exits. Per-container limits are 96 MiB, 0.35 CPU and 32 tasks. Logs rotate at 4 MB with two files.
