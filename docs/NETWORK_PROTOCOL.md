# Telemetry v1

Phase 4 adds [compact tuples and selective subtransactions](FEATURE_ACQUISITION_PROTOCOL.md). Scoped event acknowledgements now follow journal fsync.

Each stream carries repeated frames. Bytes 0–3 are an unsigned big-endian body length N (1 through 65536). Read exactly N further bytes as UTF-8 JSON. Whitespace counts toward N. No delimiter, BOM or padding. The reader rejects duplicate keys, nonfinite numbers, extra envelope fields and invalid lengths. EOF mid-frame closes the session.

Example body

```json
{"protocol_version":1,"message_id":"0123456789abcdef0123456789abcdef","message_type":"REGISTER","node_id":"http","sequence_number":0,"timestamp":1797774094.4,"payload":{"service":"http"}}
```

All seven keys are required. Version is integer 1. IDs for messages are 32 lowercase hex digits generated with UUID4. Node IDs contain 1–48 ASCII letters, digits, underscores or hyphens. Sequence is an integer from 0 through 2^63−1. Timestamp is Unix seconds in [0, 10^12). Payload is an object. Unused payload keys are ignored.

|Type|Direction and semantics|
|---|---|
|REGISTER|First client frame. service must be http, ssh, ftp, tcp or udp. Clients start at sequence 0.|
|REGISTER_ACK|Central accepts the session.|
|HEARTBEAT|Client refreshes liveness. The supplied service label is optional here.|
|HEARTBEAT_ACK|Central confirms the beat.|
|EVENT|Client sends payload.event and current stats. Only after registration. Does not refresh heartbeat.|
|EVENT_ACK|Central acknowledges accepted or retained duplicate event via reply_to.|
|STATUS|Client asks for its session status. Central replies with STATUS. Does not refresh liveness.|
|ERROR|Central sends sequence 0 and code INVALID_OR_TIMEOUT on invalid input or read deadline when writable, then closes.|
|DISCONNECT|Client ends session without an ACK.|

Normal replies use node_id central, echo the request sequence and carry reply_to equal to its message ID and state ONLINE. Clients send one outstanding request at a time. The server requires increasing request sequences within a connection, unchanged identity and no reuse of the latest 128 accepted IDs per node across connections. Replay or repeated registration on one connection causes ERROR and closure. Fresh registration on a new connection supersedes the old session.

RX counts accepted frames. BODY_RX counts the entire JSON body including metadata. FRAME_RX adds four bytes per frame. TX and FRAME_TX count responses drained to the transport for registered sessions, including errors. Pre-registration failures and rejected inbound data are excluded. These counters cannot measure delivery, TCP retransmissions, TLS, IP or Ethernet overhead.

## Phase 2 extension

Version stays 1. Phase 1 clients may omit stats and continue using the original types. Deploy the updated central before sending EVENT. REGISTER, HEARTBEAT and EVENT carry service and optional stats with listener, active, completed, requests, service_rx, service_tx, buffered, dropped, invalid and oldest_ms. EVENT carries one complete event object. ACK echoes the message ID in reply_to. After reconnect a retry uses a fresh message ID and unchanged event ID. Central suppresses repeats by node and event ID in its rolling window. Acceptance into memory precedes ACK. ACK does not guarantee durable export.

event_body counts entire accepted EVENT JSON bodies including retries. event_payload counts compact event object bytes. control_body counts other accepted inbound JSON bodies. framing_rx and framing_tx are four bytes per frame. ack_bytes counts full REGISTER_ACK, HEARTBEAT_ACK and EVENT_ACK frames including headers. control_tx counts remaining outbound frames. Avoid adding overlapping counters. See EVENT_SCHEMA.md.
