# Phase 1 validation

Windows host, Python 3.11.9, pytest 9.1.1, Docker Compose 5.8.1. Reproduce with the [README commands](../README.md#demonstration). The running project is spectre. No research performance conclusions follow from these checks.

## Repository tree

```text
SPECTRE/
  infrastructure/{Dockerfile,docker-compose.yml}
  telemetry/{__init__,__main__,protocol,client,server,registry,metrics}.py
  honeypots/{common,http_node,ssh_node,ftp_node,tcp_node,udp_node}/
  traffic_generator/ intelligence/ cuats/ baselines/ datasets/
  experiments/ benchmarks/ backend/ frontend/ research/
  scripts/lab.ps1
  tests/{unit/test_transport.py,integration/test_lab.py}
  docs/{ARCHITECTURE,NETWORK_PROTOCOL,PHASE_01_REPORT,SECURITY_BOUNDARIES}.md
  README.md pyproject.toml requirements.txt .env.example .gitignore .dockerignore
```

## Live observations

Docker reported spectre-network internal=true. All addresses below use /16. Docker stats is one instantaneous sample taken shortly after the registry snapshot. CPU can include health checks. These figures are neither averages nor bandwidth measurements.

|Container|Health|Address|CPU %|RAM MiB|
|---|---|---|---:|---:|
|spectre-central|healthy|172.18.0.2|0.27|19.17|
|spectre-traffic|healthy|172.18.0.3|0.00|16.59|
|spectre-udp|healthy|172.18.0.4|21.75|19.70|
|spectre-tcp|healthy|172.18.0.5|0.05|19.91|
|spectre-http|healthy|172.18.0.6|0.00|19.51|
|spectre-ssh|healthy|172.18.0.7|15.67|20.11|
|spectre-ftp|healthy|172.18.0.8|18.81|20.15|

Central ONLINE at 35 s uptime, 5 registered and 5 online. IDs equal service names. Ages in seconds, bytes from central's perspective.

|ID|State|Age|Seq|RX|TX|Body RX|Frame RX|Frame TX|Reconnects|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|udp|ONLINE|0.13|16|17|17|3267|3335|4268|0|
|tcp|ONLINE|1.93|15|16|16|3073|3137|4016|0|
|http|ONLINE|1.09|6|14|13|2697|2753|3254|2|
|ssh|ONLINE|1.66|15|16|16|3068|3132|4014|0|
|ftp|ONLINE|1.51|15|16|16|3074|3138|4021|0|

HTTP sent a DISCONNECT without a matching reply. After pause, central logged ONLINE → STALE → OFFLINE → CONNECTING → ONLINE. The client observed EOF and retried.

## Acceptance

|Check|Result|Evidence|
|---|---|---|
|Seven operational containers|PASS|Compose wait and inspected health|
|Five registered nodes|PASS|Five distinct services and peer IPs|
|Real TCP|PASS|Loopback socket tests and Docker ACK exchanges|
|Heartbeat processing|PASS|All five sequences advanced|
|Offline detection|PASS|HTTP stop and pause separately observed OFFLINE|
|Reconnection|PASS|Two recoveries, unchanged ID set|
|Byte accounting|PASS|Encoded lengths compared with RX and TX. Live RX difference equals 4 × RX|
|Automated tests|PASS|11 unit in 0.10 s and 3 live in 18.13 s on final runs|
|Isolation|PASS|Only internal bridge attached, seven unique IPs, no published ports|
|Documentation|PASS|Setup, topology, protocol, operations and boundaries included|

## Corrections and limits

The default Python alias was inaccessible and Docker was missing from PATH. The launcher and script-local Docker path resolved both. First run had 13 passes and one timing failure. Windows delivered an ACK before the separate drain task resumed to record its length. An inline timeout around drain removed the extra scheduling step. The image was rebuilt and both suites passed.

Registry data resets on central restart. Sampling can miss brief transitions. Only HTTP was interrupted in the Docker recovery tests. No long-duration load, packet capture or active external egress test was performed. See [security boundaries](SECURITY_BOUNDARIES.md).
