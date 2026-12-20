# Running and auditing a trial

Use PowerShell from D:\Projects\SPECTRE. The Windows Python launcher, Docker Desktop Linux engine and Git must be accessible. Start recreates project containers when the image changes. Prior live observations are volatile. Archive any needed live snapshot first.

```powershell
./scripts/lab.ps1 start
./scripts/lab.ps1 health
./scripts/lab.ps1 unit
./scripts/lab.ps1 integration
./scripts/lab.ps1 smoke
./scripts/lab.ps1 validate
./scripts/lab.ps1 standard -Seed 31
./scripts/lab.ps1 list
./scripts/lab.ps1 stats
```

The integration suite includes a smoke experiment. Run experiments sequentially. Use runstatus in another terminal and cancel to request a graceful stop before the next dispatch. Current sessions finish. An incomplete schedule is preserved and validation returns a failure for that run. A start lock under datasets/raw prevents concurrent controllers. After abrupt host failure, confirm that no controller or runner remains before manually retiring a stale active lock. A lost Docker exec connection may leave a bounded runner until its deadline. Do not rerun before it finishes.

Each new directory has a random suffix. Files are never reused. Inspect experiment_manifest.json for the exact configuration, seed, software versions, host Unix start/end times, Git HEAD, counts, anomalies and SHA-256 of companion files. HEAD describes the checkout, not uncommitted changes or a cryptographic attestation of the image. schedule.json records the plan. execution_log.jsonl receives one flushed line per finished interaction. ground_truth.jsonl adds intended semantics and association results. resource_metrics.json contains Docker CPU percentages and MiB by container. telemetry_metrics.json contains central counter deltas. correlation_report.json records unmatched IDs, ambiguity, duplicate detections and reconciliation discrepancies. Successful verification checks hashes, counts, uniqueness and matched ID coverage. The validate operation reports incomplete runs separately. Summary analysis excludes them.

## Persistent storage in Phase 3 (historical)

Phase 4 replaces window polling with the [scoped journal](PERSISTENCE_AND_RECOVERY.md).

The host polls central's atomic export during execution in parallel with Docker stats. It excludes pre-existing IDs and appends unseen compact rows to observations.jsonl with unbuffered writes on D:. No shared writable mount. Repeated identical snapshots are expected. A repeated ID in a single snapshot or conflicting content counts as a duplicate. The configured byte cap applies to observations. Other files are bounded by 500 interactions and the duration ceiling. Errors fail the run. Unbuffered writes provide immediate OS visibility but no power-loss durability guarantee.

The existing 256-record central window remains a staging buffer. At five starts per second it holds roughly 51 seconds of single-event interactions. Poll delays beyond this can cause loss. The host checks counter discrepancies and does up to five reconciliation polls after cooldown. Late arrivals beyond that window cannot be guaranteed. This is a reconciled host sink, not transactional delivery. The central collector already suppresses retransmitted event IDs inside its retention window. Such attempts cannot be counted individually from this export. Traffic counters still include accepted retransmission bytes.

## Accounting

All values are application-layer bytes across the run window, including heartbeats, warm-up and cooldown. service_rx and service_tx count drained service exchanges from the listener perspective and are compared against independently recorded client sends and receives. event_payload is compact event JSON inside event_body, which includes the entire EVENT envelope. control_body covers other inbound JSON. framed_rx = event_body + control_body + framing_rx. framed_tx includes framed ACKs and any other replies. framing_tx is already included. total = service_rx + service_tx + framed_rx + framed_tx. Avoid summing overlapping fields. No Ethernet, IP, TCP overhead or retransmission estimate is inferred.
