# Phase 4 architecture

The default lab still uses full EVENT messages. Only the host controller selects a scoped transport. Docker DNS, the existing asyncio telemetry TCP connection and port 9020 are unchanged. The five listeners and their allowlisted traffic process do not accept new destinations.

```text
traffic ──► restricted listener ──► bounded FIFO ──► client
                                      │             │
                                      │      TTL/byte/count cache
                                      │             │
                                      └──── TCP stream ────► central registry
                                                    │            │
                                               group request ◄── policy view
                                                    │            │
                                               group response ► reservation
                                                                 │
                                                  scoped journal + live window
                                                                 │
                                                      host reconciliation
```

- [Acquisition wire format](FEATURE_ACQUISITION_PROTOCOL.md)
- [Journal recovery](PERSISTENCE_AND_RECOVERY.md)
- [Budgets](BUDGET_MANAGER.md) and [byte definitions](COMMUNICATION_COST_MODEL.md)
- [Causal timing](TEMPORAL_OBSERVATIONS.md)
- [Transport trials](TRANSPORT_BENCHMARKS.md)

Node FIFO capacity and observation retention are independent. The FIFO keeps a pending event until the matching acknowledgement. The cache inserts completed events when preparing transmission. CACHE_COUNT defaults to 128 entries, CACHE_BYTES to 524288 serialized bytes and CACHE_TTL to 60 seconds. Eviction is oldest insertion first. Lookups do not renew lifetime. The byte limit excludes Python object overhead, metadata, a separate 128-entry request identity table and the FIFO. All are count bounded. A node process exit clears its volatile state.

The v1 catalogue in telemetry/catalogue.py maps fixed group names to their earliest possible phase, observation start, actual conservative publication time, canonical byte size, absolute expiry, reason, dependencies and ID. All six groups are independently serializable. Zero advertised bytes means unavailable. The resource group has no per-event measurement. Request handling checks membership in a fixed group set. It never uses group strings as paths or code.

The central live stores retain 256 full events or 256 partial records separately. Partial rows contain summary, acquired values, acquisition times, missing/unrequested names, exchange costs, expiry and state. During the transaction Adaptive.pending contains the outstanding group list. A compact summary has no address or session payload. Group sizes, availability, node/service, clocks and aggregate heartbeat statistics still reveal context. Treat these as initially observable side channels. Do not use experiment IDs, labels or clocks as model features. The full reference data is never passed to a policy.

The Policy.choose(View) interface exposes only acquired values, metadata, cost estimates, remaining bytes, age, pending groups and node availability. The current static policies make one decision at summary receipt when the acquired and pending sets are empty. A future caller could construct a new view from completed acquisitions for another decision. No estimator, feedback loop or classifier is implemented. This Python API is a separation of responsibilities, not a sandbox for untrusted policy code.

FULL requests all eligible groups. SUMMARY_ONLY stops immediately. FIXED_SUBSET requests session and temporal statistics. RANDOM_BUDGETED uses a seeded shuffle and random prefix. It is deterministic for the same arrival order. LOWEST_COST_FIRST stops after one group with the smallest predicted cost. All requests use the same reservation check. FULL in selective mode means all available groups. It does not reconstruct the full transport envelope, endpoint, duration or validation fields omitted by the summary.

Use ./scripts/lab.ps1 monitor for live registry and adaptive counters, or status for JSON. The adaptive scope resets on each activation and deactivation. Mode A without a scope provides receipt-only live monitoring. Run adaptive-smoke before adaptive-matrix. Never overlap these commands with other experiments or recovery tests.
