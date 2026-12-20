# Phase 3 engineering report

**10 verified runs, 1,540 completed interactions, 1,540 distinct stored observations and 1,540 unambiguous associations.** The initial smoke, four standard and four extended runs contributed 1,520 interactions. The final integration smoke contributed 20 more. These quantities were counted separately. Each current client opens one TCP session or sends one UDP datagram per interaction.

[Reproduce the run sequence](REPRODUCIBILITY.md) · [Machine-readable results](../benchmarks/phase03/summary.json) · [Measurement definitions](EXPERIMENT_PROTOCOL.md)

## Audit and changes

Git initially reported an unborn master branch and the entire Phase 1–2 project untracked. The remote had no refs. Existing work was committed by component before adding Phase 3. Both previous reports and the transport, schema, timestamp and byte semantics were reviewed. All 24 original tests passed before edits in 27.75 seconds. Seven healthy containers were observed. The earlier status artifact records 54 retained events. The live count after regression and checks was 96. The historical 54 is not a new baseline count. An idle spot check gave 0.22% aggregate CPU. Three complete active Docker samples averaged 20.79% CPU and 146.94 MiB. The fourth capture was truncated and excluded. These short checks cannot reproduce a historical 60-second mean.

Added traffic_generator/{config,runner,experiment,store,ground_truth,audit,analysis}.py and package initialization, three experiments/configs JSON profiles, tests/unit/test_workloads.py and tests/integration/test_workload.py. Updated the shared Docker image, Compose hostname, build context, ignore rules, scripts/lab.ps1, package version and READMEs. Added six Phase 3 documents plus benchmark JSON and SVGs. No new public listener or host mount. Raw datasets remain on D: under datasets/raw.

## Execution

All mixed profiles used the five existing listeners. Regular, burst-and-pause, randomized and intentionally unsupported interactions use fixed content. Mixed retains the constituent family for each interaction. See [definitions and limits](WORKLOAD_ENGINE.md), [independent truth](GROUND_TRUTH.md) and [leakage safeguards](DATA_LEAKAGE_PREVENTION.md).

|Profile|Seed|Plan SHA-256 prefix|Interactions|Observations|Observed span s|Mean CPU %|Mean MiB|Framed telemetry B|
|---|---:|---|---:|---:|---:|---:|---:|---:|
|smoke|31|fcb04d7766|20|20|4.931|3.482|153.347|42448|
|standard|31|55620365c0|125|125|32.428|4.457|157.299|217812|
|standard|47|8d047fb558|125|125|32.660|4.071|156.714|220542|
|standard|83|37d62f4371|125|125|32.736|4.909|156.873|220772|
|standard|31|55620365c0|125|125|32.431|5.837|156.642|221555|
|extended|31|844a9f965e|250|250|65.419|2.740|157.918|434061|
|extended|47|fccb6dbbfe|250|250|65.515|4.279|158.189|434191|
|extended|83|d4f9d9f5b8|250|250|65.765|3.204|158.250|434866|
|extended|31|844a9f965e|250|250|65.422|4.046|158.893|434350|
|smoke|31|fcb04d7766|20|20|4.933|4.123|157.675|43539|

Seed 31 yielded identical schedule hashes on repeat in each profile. The two standard observed spans differed by about 3.15 ms and telemetry differed by 3,743 bytes. Heartbeat alignment, variable serialized lengths and scheduling affect actual results. No byte-for-byte observation identity is expected.

## Observed distributions

|Measure|Samples|Minimum|Median|Mean|p95|Maximum|
|---|---:|---:|---:|---:|---:|---:|
|interarrival_ms|1530|190.622|259.703|262.902|496.296|501.414|
|duration_ms|1540|0.048|0.190|0.199|0.376|0.942|
|ssh_ms|308|0.136|0.203|0.228|0.408|0.942|
|bytes_received|1540|3.000|12.000|60.758|20.000|1025.000|
|bytes_transmitted|1540|0.000|17.000|22.508|63.000|66.000|
|connection_bytes|1540|19.000|19.000|19.000|19.000|19.000|
|session_bytes|1540|22.000|24.000|24.159|27.000|28.000|
|temporal_bytes|1540|14.000|14.000|16.899|24.000|26.000|
|protocol_bytes|1540|2.000|19.000|15.450|29.000|30.000|
|resources_bytes|1540|4.000|4.000|4.000|4.000|4.000|
|errors_bytes|1540|40.000|45.000|44.274|46.000|46.000|
|http_ms|308|0.137|0.211|0.243|0.404|0.668|
|tcp_ms|308|0.102|0.190|0.213|0.363|0.551|
|ftp_ms|308|0.148|0.210|0.239|0.398|0.642|
|udp_ms|308|0.048|0.062|0.072|0.124|0.327|
|cpu|215|0.200|1.900|3.991|14.950|18.010|
|mib|215|138.360|158.530|157.734|160.460|165.040|

Each protocol contributed 308 observations, with 75 bursty, 76 routine, 77 invalid and 80 irregular per service. The observed service-family counts were balanced across services. This does not rule out service-specific shortcuts. All 385 intended invalid interactions produced invalid observations. The other 1,155 were valid. Protocol validity is directly related to scenario construction. This is a functional check only.

All groups except resources were present in all records. Empty protocol objects and gap arrays do not imply informative measurements. The resources group is unavailable in every observation and serializes as four bytes of JSON null. Separate resource samples cover seven containers. Inter-arrivals are measured at service callbacks, so variable delay can produce gaps below the dispatch interval. CPU is summed container percent relative to one core. Means in the table pool Docker samples.

![Observed family counts](../benchmarks/phase03/families.svg)
![Duration by service](../benchmarks/phase03/duration.svg)
![Serialized group sizes](../benchmarks/phase03/groups.svg)

## Accounting and limitations

Service RX was 93,568 B and TX was 34,663 B. The 1,063,496 B of compact event objects are included in 1,607,607 B of EVENT bodies. Adding 408,749 B control bodies and 10,816 B incoming headers gives 2,027,172 B toward central. ACKs added 676,964 B including 10,816 B headers. Thus telemetry was 2,704,136 B bidirectionally and total application communication was 2,832,367 B. Network-layer costs were not measured.

Offline replay checked event IDs, file integrity, expected validity, every session's byte totals, plan equality and candidate endpoints. Match rate was 100%. Missing, ambiguous, unmatched, duplicate, dropped and unrecorded counts were zero within the captured windows. This does not prove zero wire loss or exclude attempts already deduplicated by central. No reconnect occurred during measured trials. Host polling depends on the bounded live buffer and shared Docker clock. Abnormal shutdown can leave a partial run. See the protocol for storage and cancellation limits.

The original standard profile used 62.5 seconds, rejected before launch by integer validation. The deadline was corrected to 63. The first final integration run passed four tests then failed readiness preflight before dispatch. All containers were healthy on reinspection. The failing check originally conflated isolation and health. It now rejects unsafe settings immediately and waits up to 25 seconds for healthy probes. Neither failed preflight generated an experiment dataset. No launched trial was excluded. All 44 tests then passed in 41.79 s, including 39 unit and five live integration tests. The seven containers remained healthy, with a single internal bridge and no published ports. No external security probes were sent.

## Acceptance

|Criterion|Result|Evidence|
|---|---|---|
|1 Prior functionality|PASS|All 24 original tests retained|
|2 Five services|PASS|308 observations each|
|3 Five families|PASS|Mixed schedule and four constituents|
|4 Allowlist|PASS|Invalid target and port tests|
|5 Real communication|PASS|Docker sockets and peer reconciliation|
|6 Seeded scheduling|PASS|Repeat hashes|
|7 Separate truth|PASS|Independent execution and truth files|
|8 Correlation|PASS|1,540 offline replay matches|
|9 Persistence|PASS|Ten verified directories beyond live retention|
|10 Missing and ambiguous handling|PASS|Unit cases and explicit row states|
|11 Leakage controls|PASS|Strict projection and early-access rejection|
|12 Costs|PASS|Service and framed telemetry totals|
|13 Multiple seeds|PASS|31, 47, 83 and repeated 31|
|14 Resources|PASS|215 samples|
|15 Automated tests|PASS|44 passed|
|16 Documentation|PASS|Linked protocols and reproduction commands|

No learning, uncertainty estimation, scheduling algorithm, dashboard or subsequent phase was implemented.
