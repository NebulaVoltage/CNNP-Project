# Internal service contracts

One service per node shares an asyncio event loop with the telemetry client. Binding precedes registration. Only scripts/check.py in the traffic container initiates demonstration requests. It accepts no destination arguments. The default process stays idle.

|DNS endpoint|Accepted input and reply|Observation|
|---|---|---|
|http:8080 TCP|One GET or HEAD, HTTP/1.0 or 1.1, origin path, CRLF headers, no content length or transfer encoding. 4096 bytes total. 200 with Ready and newline for GET, headers only for HEAD. Malformed complete headers get 400.|Method category and /, /health or other. Queries and headers discarded.|
|ssh:2222 TCP|Server sends SSH-2.0-Spectre with CRLF. One SSH-2.0 identification line up to 255 bytes with CRLF, then close.|Version and line length only. No key exchange, authentication or shell.|
|ftp:2121 TCP|220 greeting, NOOP → 200, SYST → 215, QUIT → 221. Case insensitive, CRLF, 256 bytes per line, 16 lines. Other input gets 502 then close.|Frequency by allowed verb or other, final response category. No credentials or data channels.|
|tcp:9000 TCP|Up to 16 LF-terminated records of at most 1024 bytes each. ACK plus LF per complete record.|Record lengths including terminators and gaps between completed reads.|
|udp:9001 UDP|Receive only. 1–1024 bytes valid. At most 32 event candidates per one-second window per node.|One summary per admitted datagram. Empty and oversized inputs counted invalid. Excess arrivals count toward drops. No replies.|

Each TCP listener accepts up to 16 concurrent sessions with a four-second total deadline. Excess connections close immediately and increase drops. An incomplete or oversized request can close without a reply. A handler failure records a category and closes that socket. Traffic bytes count consumed bytes and drained writes, excluding unread trailing input and network headers.

Shutdown stops accepts, waits for bounded handlers, allows one second for remaining queued events and signals telemetry to disconnect. Pending data can be lost on shutdown. Docker allows 20 seconds for exit. Docker health checks snapshot freshness using a minimal Python process. Listener state is sampled separately in telemetry. For service verification run the check action and inspect export.
