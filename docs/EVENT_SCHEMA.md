# Event schema 1

Every JSONL row describes a completed TCP session or a single received UDP datagram. See telemetry/events.py for validation and honeypots/common/service.py for construction. The central receiver checks identity against the registered node, service port, types, field allowlists, sizes and basic consistency. Events are capped at 4096 compact JSON bytes. Validation cannot establish that a peer told the truth.

|Field|Meaning|
|---|---|
|schema_version|Integer 1|
|event_id, session_id|Fresh 32-digit hex UUIDs assigned when building the summary. One session per datagram for UDP.|
|node_id, service_type|Configured node ID and protocol name|
|event_type|session_end or datagram|
|timestamp_utc|ISO 8601 UTC at accept handling or datagram callback|
|monotonic_elapsed_ns|Start offset from module initialization in that node process. Resets on restart.|
|source_endpoint, destination_endpoint|IPv4 and port arrays. Peer from socket and local endpoint from the single Docker interface and configured port.|
|bytes_received, bytes_transmitted|Service application bytes only|
|duration_ms|Monotonic time until summary construction, including local processing|
|protocol_valid|Whether the observed exchange completed without a recorded error|
|response_category|Final response code or category, null if none|
|error_category|invalid, timeout, io, limit, internal or null|
|groups|Six independently compact-JSON-serializable groups described in FEATURE_GROUPS.md|

The event contains no raw request bodies, arbitrary paths, headers, software banners, command arguments, scenario identifiers or labels. Endpoint and timing metadata still identify activity. Restrict access to exported files. Use the export action for a JSONL snapshot. Export reads the latest atomic file, refreshed on changes at the 250 ms server tick. The most recent 256 unique events are retained globally. Central restart clears storage.
