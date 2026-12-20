# Causal observation audit

A single event is generally insufficient to distinguish intended routine, bursty and irregular timing. Session statistics may describe just one message. Some protocols always have a single useful exchange. The Phase 3 generator varies cross-session timing that the single event does not describe.

|Group|Earliest possible signal|Current publication|
|---|---|---|
|connection|socket accept or datagram arrival|completed summary metadata, then explicit retrieval|
|session|prefix of completed reads|final values only after completion and retrieval|
|temporal|second arrival or completed record|final values only after completion and retrieval|
|protocol|validated protocol unit|completed values after retrieval|
|errors|termination for final status|after completion and retrieval|
|resources|unavailable|never eligible|

The compact summary is created during transmission preparation, after session completion. It reports the start timestamp and conservative availability time. Central receipt is later. Acquired-at timestamps mark response validation. These clocks are UTC Unix seconds on a shared Docker host. Time comparisons assume the common host clock, not synchronized distributed machines.

telemetry.policies.trailing(records, end, width) selects only records whose summary was ready and received by end, with starts in the closed interval [end-width,end]. It returns start, end, availability, count, mean gap and population gap variance. Missing gaps are null. Select a stable stream or a specific node before calling it. It does not use labels, later-arriving evidence or detailed group values. Future code using detailed groups must additionally check each acquired_at. Old summaries can disappear from the bounded live window. Persisted rows are needed for longer retrospective windows.

Mixed behaviour remains constituent-level independent truth. A trailing window can contain multiple constituents. Preserve that composition separately for later study. Do not assign a single label based on the last event, use future boundaries or reconstruct earlier features from completed aggregates.
