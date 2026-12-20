# SPECTRE · Phase 4

[Engineering report](docs/PHASE_04_REPORT.md) · [Adaptive transport](docs/ADAPTIVE_TELEMETRY.md) · [Benchmarks](docs/TRANSPORT_BENCHMARKS.md)

From PowerShell run `./scripts/lab.ps1 start`, then `./scripts/lab.ps1 adaptive-smoke`. Review the checks before running `./scripts/lab.ps1 adaptive-matrix`. The matrix runs 32 sequential trials. Use a separate terminal for `./scripts/lab.ps1 monitor`. Keep other tests and experiments stopped during measurement. The default mode after each trial is A. Read the [journal and recovery guide](docs/PERSISTENCE_AND_RECOVERY.md) before handling private data.

## Earlier experiments

Counterfactual Information-Gain-Driven Adaptive Telemetry Scheduling for Distributed Honeypot Networks  
Computer Networks and Network Programming (CNNP)

Five restricted listeners send full session events to central. The traffic container remains idle until a fixed check or controlled workload runs. CUATS remains an unvalidated hypothesis. See the [Phase 2 report](docs/PHASE_02_REPORT.md), [service contracts](docs/HONEYPOT_SERVICES.md), [schema](docs/EVENT_SCHEMA.md) and [feature timing](docs/FEATURE_GROUPS.md).

[Phase 3 engineering report](docs/PHASE_03_REPORT.md) · [Measured statistics](benchmarks/phase03/summary.json)

## Controlled experiments

After starting the lab, use `./scripts/lab.ps1 smoke`, then `./scripts/lab.ps1 validate` and `./scripts/lab.ps1 stats`. Ground truth and session observations stay separate under ignored datasets/raw directories. Only aggregate charts and statistics are published for Phase 3.

Read the [workload engine](docs/WORKLOAD_ENGINE.md), [experimental protocol](docs/EXPERIMENT_PROTOCOL.md), [ground truth](docs/GROUND_TRUTH.md), [leakage safeguards](docs/DATA_LEAKAGE_PREVENTION.md) and [reproduction guide](docs/REPRODUCIBILITY.md). Integration tests now include a real smoke run. Do not overlap them with another experiment.

## Demonstration

Use PowerShell with Docker Desktop running Linux containers and Python 3.11. The runtime uses only the standard library. If pytest is missing, install requirements.txt in a project virtual environment. The script uses the Windows py launcher and falls back on the local Docker installation in D:\Docker.

```powershell
Set-Location D:\Projects\SPECTRE
./scripts/lab.ps1 unit
./scripts/lab.ps1 start
./scripts/lab.ps1 health
./scripts/lab.ps1 integration
./scripts/lab.ps1 check
Start-Sleep -Seconds 3
./scripts/lab.ps1 export | Set-Content -Encoding utf8 observations.jsonl
./scripts/lab.ps1 status
./scripts/lab.ps1 diagnostics
./scripts/lab.ps1 monitor
```

Exit the monitor with Ctrl+C. In a second terminal try the following commands. Stop the lab only after the demo.

```powershell
./scripts/lab.ps1 restart http
./scripts/lab.ps1 logs
# Ctrl+C ends log streaming
./scripts/lab.ps1 stop
```

Start validates Compose, builds central's shared image and waits for health. Stop retains containers. Integration temporarily stops and pauses spectre-http, restoring it after each check. Plain pytest skips live tests unless SPECTRE_LIVE=1. Use defaults for the test timing windows.

For overrides copy .env.example to infrastructure/.env. Use unique IDs and positive seconds with HEARTBEAT well below two thirds of OFFLINE. EVENT_CAPACITY controls per-node FIFO slots. Run start again after edits. Defaults of 2 and 6 seconds are engineering choices.

If Docker is unavailable, check Desktop and docker version. Initial builds need registry access. For name conflicts inspect the existing project before starting. For unhealthy clients inspect logs for duplicate IDs, check central health and confirm the timing settings. If a test is interrupted while paused, run docker unpause spectre-http and start again.

See [architecture](docs/ARCHITECTURE.md), [protocol](docs/NETWORK_PROTOCOL.md), [boundaries](docs/SECURITY_BOUNDARIES.md) and [validation report](docs/PHASE_01_REPORT.md).
