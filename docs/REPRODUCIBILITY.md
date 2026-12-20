# Reproducibility procedure

From a clean checkout on D: with Python 3.11, Docker Desktop and Git, use a clean experiment directory or record which directories already exist. Never discard earlier runs to obtain a cleaner result. The reporting command aggregates all complete runs in this checkout, including the integration smoke. The original measurements used an initial smoke and one additional integration smoke.

```powershell
Set-Location D:\Projects\SPECTRE
$ErrorActionPreference = 'Stop'
./scripts/lab.ps1 start
./scripts/lab.ps1 health
./scripts/lab.ps1 smoke
./scripts/lab.ps1 validate
foreach ($s in 31,47,83,31) {
    ./scripts/lab.ps1 standard -Seed $s
    ./scripts/lab.ps1 validate
}
foreach ($s in 31,47,83,31) {
    ./scripts/lab.ps1 extended -Seed $s
    ./scripts/lab.ps1 validate
}
./scripts/lab.ps1 unit
./scripts/lab.ps1 integration
./scripts/lab.ps1 validate
./scripts/lab.ps1 stats
```

Review smoke and standard resources and discrepancies before scaling. Stop if the controller or validator reports problems. A running or incomplete manifest is printed but is never treated as verified. Run checks in isolation without the separate measure or check command during experiments. Prior Phase 2 evidence is preserved in docs.

|Profile|Interactions cap|Deadline s|Default seed|Warm-up / cooldown s|
|---|---:|---:|---:|---:|
|smoke|20|10|31|1 / 3|
|standard|125|63|31|1 / 3|
|extended|250|125|31|1 / 3|

All enable mixed across all five services, five starts/s maximum, concurrency three, jitter 120 ms, 300 ms pause after four burst constituents, up to three irregular TCP lines and a 4 MiB observation cap. The duration is a deadline, not a fixed observation length. The cap usually ends dispatch sooner.

Compare the schedule.json SHA-256 in each manifest for same-profile and same-seed plans on the same Python and OS version. File checksums can differ with line endings on another OS. Actual observation times, ephemeral ports, UUIDs, heartbeat alignment, bytes of serialized variable-length fields, durations and Docker usage can vary. Summary span is the interval between first and last observed session starts. Gaps are successive ordered observation starts within each run across all services. Negative clock adjustments and timestamp resolution can affect these measurements. Percentiles use nearest rank for p95 and ordinary median for p50. Resource summaries pool periodic Docker samples with equal weight. They omit warm-up or cooldown portions that fall outside sampling and include measurement overhead.

The host verifies checksums and replays the schedule and correlations offline, including validity against intended outcomes. A successful replay does not show classification utility. The raw input remains on the experiment host. Published aggregate results can be compared with a fresh run but cannot reconstruct private local observations.
