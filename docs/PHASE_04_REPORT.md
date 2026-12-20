# Phase 4 engineering report

**62 tests passed. 32 matched trials delivered 640 distinct records within their respective scopes.** The lowest total observed telemetry was compact batched full events. No classifier was trained. The results do not establish that discarding detail preserves performance.

## Starting point

The prior three reports, schema, timing semantics, framing and collector were reviewed before changes. The checkout began clean at ab73cf8 with 22 commits. The original 44 tests passed in 42.28 s. The existing validator replayed the stored runs. Re-summing the ten original manifests and companion measurements yielded 1,540 observations, 2,704,136 telemetry bytes, 128,231 service bytes and 215 resource samples averaging 3.99% combined CPU and 157.73 MiB. Separate regression smoke directories were excluded from that baseline. Seven containers were healthy on the internal network. Earlier raw data and Phase 3 benchmark summaries were preserved.

The earlier host repeatedly polled a 256-event export. An in-memory receipt could precede host export. Full JSON repeated field names, status and identifiers. Each completed observation had a dedicated reply. Phase 4 introduces a dedicated central journal, compact encodings, batching and an explicit request path.

## Implementation and commit map

|Area|Files and role|
|---|---|
|Ingestion|telemetry/journal.py, traffic_generator/scope.py and experiment.py replace live-window polling with an experiment file and durable ACKs|
|Local retention|telemetry/catalogue.py and client.py expose six groups, bounded retention, expiration and reply correlation|
|Selection|telemetry/policies.py and adaptive.py hold policy views, reservations, partial observations and trailing windows|
|Transport|telemetry/protocol.py, server.py and __main__.py extend framing, accounting and monitoring|
|Operations|Compose, .env.example, .gitignore, pyproject.toml, scripts/lab.ps1 and README configure the lab|
|Evidence|traffic_generator/phase04.py and compare.py, tests/unit/test_phase04.py, tests/integration/test_adaptive_restart.py, benchmarks/phase04 and docs|

Branch phase-4 contains incremental commits for these components, tests, safety corrections, measurements and documentation. No earlier history was rewritten. See [architecture and data flow](ADAPTIVE_TELEMETRY.md), [wire sequence](FEATURE_ACQUISITION_PROTOCOL.md), [storage](PERSISTENCE_AND_RECOVERY.md), [budget semantics](BUDGET_MANAGER.md), [timing audit](TEMPORAL_OBSERVATIONS.md) and [cost model](COMMUNICATION_COST_MODEL.md).

## Evidence

The [benchmark tables](TRANSPORT_BENCHMARKS.md) include actual costs, group counts, acquisition latency, estimation errors, cache activity and CPU and memory. The eight configurations used the same schedule for each seed block, 31, 47, 83 and 31 again. Every trial had 20 distinct IDs and matched service totals. All 640 expected records persisted. No measured trial reported a missing observation, acquisition failure, exhausted reservation or budget violation. This is count reconciliation. The compact summary deliberately lacks endpoints needed for Phase 3 label association.

An actual fixed-subset smoke exchange is excerpted below with identifiers and absolute times omitted. The summary advertised lengths. The policy chose session and temporal. The node returned just those two groups. The server committed the row before draining FEATURE_ACK.

```json
{
  "summary_excerpt": {"sizes":[19,24,14,29,45,0]},
  "request_excerpt": {"groups":["session","temporal"]},
  "response_excerpt": {"values":{"session":{"sizes":[13],"count":1},"temporal":{"gaps_ns":[]}},"missing":[]}
}
```

The recorded row cost was 948 framed bytes including its summary, the pre-dispatch acquisition estimate was 680 B, and request-to-validated-response time was 0.541 ms. The benchmark denominator excludes standalone smoke and recovery checks. The compact summary leaks lengths and group availability. Aggregate status remains visible in control traffic. No full-information store is supplied to policies.

## Failures and fixes

- An invalid interpolation in the Compose cache environment initially prevented configuration parsing. Corrected before starting the new services.
- A 350 ms batching delay yielded eight frames for eight smoke events. Increasing it to 1.4 seconds yielded five batches on the same deterministic smoke schedule, trading latency for coalescing.
- Two tests initially shared the same module basename, blocking joint pytest collection. Renaming the live restart module fixed collection. The full rerun passed 56 unit/loopback and six live integration tests in 61.01 s.
- The 100-byte acquisition smoke blocked optional requests and spent zero acquisition bytes. Concurrent tests exercised 40 reservation attempts, settlement, windowing, overrun detection and total-budget infeasibility. Scoped loopback tests covered missing and expired responses, wrong IDs, timeout, storage refusal without a durable ACK, batch acknowledgements and partial values. Journal tests covered duplicate offers and torn-tail reopening. Docker recovery retained six durable records across a central process restart and appended six more. The existing HTTP stop/start and pause/resume tests also passed.
- The matrix used the rebuilt image with the 1.4-second timer. Subsequent hardening stabilized retry choices, guarded mode transitions, counted failed dispatches earlier and condensed monitor output. The final image was rebuilt and tested. The matrix was not repeated after those changes. No measured matrix trial used a retry or failed dispatch.

## Reproduction

Use Docker Desktop Linux containers and PowerShell with Python 3.11 and pytest. Preserve any previous generated summary before intentionally regenerating it. Run operations sequentially.

```powershell
Set-Location D:\Projects\SPECTRE
git switch phase-4
./scripts/lab.ps1 start
./scripts/lab.ps1 health
./scripts/lab.ps1 adaptive-smoke
./scripts/lab.ps1 adaptive-matrix
py -3.11 -m traffic_generator.compare
$env:SPECTRE_LIVE='1'
py -3.11 -m pytest -q
Remove-Item Env:SPECTRE_LIVE
./scripts/lab.ps1 validate
./scripts/lab.ps1 status
```

The final state is A, FULL, no active scope, five online services and seven healthy non-root containers on spectre-network, internal=true. No published ports. Only the dedicated journal directory is mounted writable on central. No public probes were used. This unauthenticated prototype assumes trusted lab peers. Durable data and ground truth stay under local ignored directories. The central restart test interrupts the lab. Do not overlap tests with a measurement.

## Acceptance

|#|Criterion|Result and evidence|
|---|---|---|
|1|Existing functionality|PASS · original tests retained|
|2|Persistent ingestion|PASS · fsync journal and restart replay|
|3|Cache bounds|PASS · count, byte, TTL tests|
|4|Mandatory summaries|PASS · 400 matrix summary frames|
|5|Availability|PASS · catalogue and explicit null resource exclusion|
|6|Real selective sockets|PASS · 320 request transactions|
|7|Partial storage|PASS · summary-only and subset journals|
|8|Policy isolation|PASS · metadata-only initial views and returned-key checks|
|9|Bidirectional communication|PASS · registry and ledger reconciliation|
|10|Independent transport comparison|PASS · A, B, C and D reported separately|
|11|Documented budget semantics|PASS · atomic reservations and exhaustion checks|
|12|Static policies|PASS · five policies in each block|
|13|Temporal safety|PASS · receipt and availability cutoff test|
|14|Failure recovery|PASS · controlled socket, storage and Docker tests|
|15|Matched experiments|PASS · four blocks including a repeat|
|16|Tests|PASS · 62 passed|
|17|Isolation|PASS · runtime inspection and integration checks|
|18|Resources|PASS · per-trial Docker samples|
|19|Documentation|PASS · linked protocols, benchmarks and commands|

Limits include host-backed fsync semantics, volatile cache and budget state across restarts, one decision per observation, sampled resources and control timing variation. A total limit flags infeasibility without suppressing mandatory frames. The measurements exclude network headers and retransmission costs below the application. No CUATS algorithm, learning, classifier or dashboard is included.
