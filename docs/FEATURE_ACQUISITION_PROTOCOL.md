# Acquisition protocol v1

Keep the original four-byte unsigned big-endian JSON length prefix and 65536-byte body maximum. Original messages remain objects. New compact messages use a seven-element JSON tuple in the existing envelope order (version, message ID, type, node ID, sequence, timestamp, payload). Both forms decode to the same validated in-memory envelope. New types require upgraded peers. Default A interoperates with old clients. The lab upgrades the common image together.

Registration and heartbeat ACKs announce transport mode and active journal scope. The host waits for all five nodes to report that mode before starting the traffic process. Only one transaction is active on each node connection.

```text
node                                           central
  OBSERVATION_SUMMARY(seq, id, times, sizes) ──►
                                 choose groups, reserve
  ◄── FEATURE_REQUEST(seq, reply_to, id, rid, groups)
  FEATURE_RESPONSE(seq, id, rid, values, missing) ──►
                               validate, append, fsync
  ◄── FEATURE_ACK(seq, reply_to, rid, durable)
                                 reconcile reservation
```

For an empty decision or denied reservation the central server persists the summary and sends SUMMARY_ACK. A zero-value response can be FEATURE_UNAVAILABLE or FEATURE_EXPIRED. The latter covers a cache miss after either expiry or eviction. A partial FEATURE_RESPONSE lists omitted requested groups as missing. Correlation checks the socket owner, sequence, observation, token, echoed message ID and allowed group set. The request token equals the observation UUID for this one-request design. A retried transaction uses the same token. A cached token with different groups is rejected. Identical queries replay values only while retained.

The inner feature response shares the summary sequence. It is consumed inside the transaction, outside ordinary next-sequence handling. Central waits two seconds for it. A timeout aborts the stream. Reconnect replays the queued summary. Up to two feature dispatches per ID are attempted within the bounded 1024-entry attempt table. After exhaustion a failed summary is journaled. The attempt table resets on restart. A durable duplicate gets SUMMARY_ACK without reacquisition. Receipt retries of the underlying Phase 1 client continue with bounded backoff until success or shutdown. Transport failure releases reservations with observed spend. No independent CANCEL frame is required with one in-flight exchange. Shutdown stops accepts, drains or closes the connection and releases local resources.

PACK and BATCH carry rows of ordered full-event values defined by telemetry/adaptive.py FIELDS followed by six group values in GROUPS order. The receiver reconstructs the original object and validates it. PACK sends one row. BATCH collects up to eight for at most 1.4 s after dispatch preparation. Shutdown wakes the timer. BATCH_ACK echoes the batch message ID and follows persistence of every row. An interrupted batch can commit a prefix. Replay skips durable IDs.

Size vector order is connection, session, temporal, protocol, errors, resources. Availability is implied by positive length. Schema and catalogue version are fixed to v1. Start is event UTC in Unix seconds. Ready is node cache publication and expires is its Unix retention deadline. Runtime eviction uses monotonic time.
