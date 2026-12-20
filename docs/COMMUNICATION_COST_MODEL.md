# Communication measurement

The experiment snapshots central before dispatch and after cooldown. Differences are observations within those windows. The adaptive ledger counts complete application frames read or drained across the telemetry TCP stream. The registry independently counts frames by direction. The trial checks for equality of adaptive bytes and registry framed_rx plus framed_tx. The host also compares service TX/RX deltas against the traffic process. Unread or incomplete frames and OS TCP retransmission, DNS, Docker management traffic, IP and physical framing are outside these measurements.

|Counter|Unit and scope|
|---|---|
|bytes|Total framed telemetry in both directions|
|framing|Four bytes per telemetry frame, already included in bytes|
|HEARTBEAT, HEARTBEAT_ACK, REGISTER, REGISTER_ACK, DISCONNECT|Control bytes including headers|
|EVENT, PACK, BATCH and respective ACKs|Full-event transport broken out by request and ACK|
|batch_overhead|Framed batch size minus compact row encodings. Excludes ACK.|
|OBSERVATION_SUMMARY, SUMMARY_ACK|Framed mandatory summary and standalone acknowledgement|
|summary_payload|Compact summary object alone. Overlaps framed summary.|
|request, response, negative, feature_ack|Framed selective request, returned values, negative responses and terminal ACK|
|retry_bytes|Subset of traffic identified as repeated selective attempts in the recent token history|
|service|Application request and response bytes at the five listeners, separate from telemetry|

Acquisition spend = request + response + negative + feature_ack. The first request also serves as an implicit receipt of the summary. Its bytes are charged once to acquisition. Mandatory heartbeat traffic varies with probe alignment and duration. Compare both gross totals and telemetry minus control. The latter still includes observation framing and all acquisition overhead. Reported batch overhead is not additive. A nonzero cache expiry counter may refer to prior runs sharing the node process.

Before sending, the estimator uses only advertised group lengths and names. Predicted transaction bytes = 600 + sum(length + 2 × ASCII name length + 6) over selected groups. The fixed allowance approximates tuple fields, request ID, correlation and ACK overhead. It is not a trained parameter. Observed absolute error uses actual encoded request, response and ACK frame sizes. Compute means only across dispatched and completed transactions. The per-row journal cost includes the summary and pre-encoded final ACK size. The live ledger charges a final ACK only after its write drains. Use live totals when investigating failed exchanges.

Latency starts before request construction and ends at response validation, before persistence and ACK. The reported mean covers successful measured exchanges only. Batch flush delay and fsync latency are additional. Compact packing reduces repeated key strings at the expense of schema coupling and reconstruction. Batching amortizes envelopes and receipts while delaying dispatch. Selective acquisition incurs extra serialization, a round trip and cache retention. No isolated CPU serialization microbenchmark was used. Resource measurements are aggregate Docker samples and include other application work. Application costs do not imply classifier utility.
