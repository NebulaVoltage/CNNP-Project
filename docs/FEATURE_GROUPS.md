# Observation timing

Only completed observations are transmitted in this phase. Do not treat a final summary as a start-time feature vector. Capture prefixes at decision time if adding live decisions later. Exclude IDs, endpoints and absolute clocks from model inputs to avoid identifying the generator.

|Group|Earliest observation|Fields|
|---|---|---|
|connection|Start|transport. Endpoint and start clocks are envelope metadata.|
|session|During|sizes for completed reads only, count for the prefix so far. UDP count is node-wide since startup.|
|temporal|During|gaps_ns after a second completion. UDP uses consecutive node arrivals, including rate-limited ones.|
|protocol|During|HTTP method/path category after headers, SSH version/length after identification, FTP counts after each line. Empty object for opaque protocols.|
|errors|End for exported values|reason plus cumulative node invalid and dropped counters before enqueue. A later overflow appears in node stats.|
|resources|Unavailable per event|null. Docker measurements are separate.|

Final duration, totals, validity, last response and termination are end-only. No gap is represented by an empty array. No parsed field is represented by null. Resources serialize as four bytes for JSON null. Buffer.group(event_id, name) returns compact JSON bytes while retained. Central group_sizes describes the latest unique event for each node and excludes key names surrounding the groups.

One event loop owns the FIFO. EVENT_CAPACITY sets 1–1024 slots per node, default 128. Overflow discards the newest arrival to protect the unacknowledged head. oldest_ms measures monotonic age or null when empty. The sender sleeps on readiness or heartbeat deadline, retries an unacknowledged head after reconnect and removes it only after a matching ACK. No adaptive selection occurs.
