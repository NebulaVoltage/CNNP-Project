# Phase 2 engineering report

## Baseline and changes

Before editing, Git listed the Phase 1 files and directories as untracked with no tracked changes. The existing source and Phase 1 report were inspected. All seven containers were healthy. All 14 existing tests passed in 17.68 s before edits, including stop/start and pause/resume. [Baseline samples](phase1-idle.log.txt) span 19:19:06–19:20:06 local.

Added honeypots/common/{service,handlers}.py, package initializers, telemetry/events.py, scripts/{check,measure}.py, tests/unit/test_events.py and tests/integration/test_services.py. Updated telemetry/{client,server,registry,protocol,__main__}.py, infrastructure/{Dockerfile,docker-compose.yml}, scripts/lab.ps1, .dockerignore, .gitignore, .env.example, pyproject.toml and READMEs. Updated architecture, protocol and security docs. New [service](HONEYPOT_SERVICES.md), [schema](EVENT_SCHEMA.md) and [feature](FEATURE_GROUPS.md) references accompany this report and its evidence files.

## Final topology and accounting

Docker inspected spectre-network as internal, with seven healthy containers and no published ports. All names prefixed spectre-. Traffic 172.18.0.2 idle between commands. Central 172.18.0.3 TCP 9020. All addresses /16. The [registry snapshot](phase2-status.json) had five ONLINE nodes, listeners true, no active sessions, 0 buffered of 128 per node, 0 drops and 54 retained events of 256. HTTP reconnected twice.

|Service|IP|Events|Service RX/TX B|Framed telemetry to/from central B|Latest group bytes¹|
|---|---|---:|---:|---:|---|
|udp|172.18.0.4|9|27/0|29890/17322|19 / 23 / 24 / 2 / 45 / 4|
|tcp|172.18.0.5|9|72/72|29888/17325|19 / 25 / 19 / 2 / 40 / 4|
|ssh|172.18.0.6|9|117/153|30246/17313|19 / 24 / 14 / 29 / 45 / 4|
|ftp|172.18.0.7|9|162/342|30321/17319|19 / 27 / 25 / 28 / 41 / 4|
|http|172.18.0.8|18|387/1080|39119/18784|19 / 24 / 14 / 33 / 45 / 4|

¹ Connection / session / temporal / protocol / errors / resources. Actual latest compact serialized sizes. See [six exported examples](sample.jsonl) with original IDs and timestamps. One round consumed 85 B and sent 183 B at listeners. Nine rounds yielded 765 B and 1647 B respectively. One round came from integration and eight from measurement.

Central received 352 accepted messages. 56,231 EVENT body bytes (including 37,517 event object bytes) + 101,825 control body bytes + 1,408 header bytes = 159,464 framed bytes. Replies were 88,063 framed ACK bytes including 1,404 header bytes. Counters exclude Ethernet/IP/TCP overhead. Monitoring uses current-process service totals and central-lifetime telemetry totals.

## Resources

Arithmetic means of summed per-container Docker stats, CPU in percent of one core and memory in MiB. Peak is the largest single-container CPU sample. CPU snapshots can miss short bursts.

|Window|Samples|Mean CPU %|Peak %|Mean memory MiB|
|---|---:|---:|---:|---:|
|Phase 1 idle|31|14.47|21.61|139.27|
|[Phase 2 idle](phase2-idle.txt)|32|2.94|3.23|140.33|
|[Eight checks](phase2-active.txt)|4|20.68|21.81|145.94|

The Phase 1 traffic process waited on an event yet sampled 16.01% CPU at 19:19:08. Its ten-second probes took about half a second each and imported the asyncio application. The lighter -BS freshness check reduced observed spikes while the central 250 ms polling interval remained unchanged. This supports probe overhead as a contributor, without isolating every source. Active figures include Python check startup. Unchanged 0.35 CPU and 96 MiB per container. No sustained-load inference.

## Verification

Final runs passed 20 unit tests in 4.14 s and four Docker tests in 21.41 s. Original 11 + 3 and new 9 + 1 all passed. No unexpected test failures. The deliberate HTTP pause produced EOF, followed by automatic reconnect and later successful HTTP exchanges. Review also moved address resolution before bind to avoid accepting before endpoint initialization, restricted validation logging to exception categories and extended shutdown grace.

|Acceptance criterion|Result|Evidence|
|---|---|---|
|1 Operational containers|PASS|Seven healthy|
|2 Telemetry continuity|PASS|All five heartbeat timestamps advanced|
|3 Listeners|PASS|Fixed exchanges and UDP receipt|
|4 Real events|PASS|Six matching summaries per round|
|5 Schema|PASS|Malformed fields rejected|
|6 Independent groups|PASS|Round-trip sizes checked|
|7 Bounded queues|PASS|Overflow and UDP limit tests|
|8 Collection and export|PASS|JSONL read from live central|
|9 Accounting|PASS|Socket lengths and frame equations checked|
|10 Regression|PASS|14 original tests|
|11 New tests|PASS|10 additional tests|
|12 Isolation|PASS|Runtime bridge, membership, ports, user and mount checks|
|13 Resources|PASS|Samples above|
|14 Documentation|PASS|Linked references and README|

## Reproduction and limits

Follow [README](../README.md) from the repository root. Run ./scripts/lab.ps1 measure after integration for eight additional fixed checks. Run tests sequentially without other traffic. The integration suite deliberately interrupts HTTP. No external probes, authentication, transfer, attack generation or scheduling. Counters and IDs are process-local, queues and central storage are volatile, duplicate suppression ends at eviction, and device/kernel losses before delivery cannot be measured. Monitor snapshots may miss brief sessions. See [boundaries](SECURITY_BOUNDARIES.md).
