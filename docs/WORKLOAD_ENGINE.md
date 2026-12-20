# Controlled workload engine

The host reads one JSON profile in experiments/configs and passes its validated content to a single Python process inside spectre-traffic. The runner requires that hostname and has no user-supplied destination argument. Both plan construction and validation run there again. Before launch the host inspects all seven containers for health, sole attachment to the named internal network and no published ports. Only the five keys in telemetry.events.PORTS can become endpoints. The runner prefixes each with spectre-.

|Family|Plan and intended ground truth|Possible observation and caveat|
|---|---|---|
|routine|Valid exchanges with a constant additional half-jitter delay|Fairly stable gaps. OS delays can dominate.|
|bursty|Valid exchanges at minimum spacing with an additional pause after every burst_size constituent starts|Shorter gaps within blocks. Pauses and block boundaries may coincide.|
|irregular|Uniform integer extra delay from zero to jitter_ms. TCP repeats the same line 1 through session_lines times.|Variable spacing and TCP session sizes. Other services use the same valid bytes.|
|invalid|One harmless unsupported or incomplete exchange, routine spacing|Validation error intended. This family is directly related to validity, with strong size artifacts.|
|mixed|Shuffle blocks of the four constituents. Within each block shuffle enabled services once. Repeat to the cap.|The row label is the constituent. A partial last block can create imbalance.|

All families apply to every enabled service. With a family subset the same block rule uses that subset. Including mixed selects all constituents. No category represents a confirmed real-world threat.

|Target|Valid exchange|Invalid case|
|---|---|---|
|spectre-http:8080|GET / HTTP/1.0|Unsupported OTHER method|
|spectre-ssh:2222|SSH 2.0 lab identification|Non-SSH identification|
|spectre-ftp:2121|NOOP then QUIT|Unsupported OTHER verb|
|spectre-tcp:9000|One or more fixed LF records|EOF without LF|
|spectre-udp:9001|Three bytes|1025 zero bytes, one above the application validity limit|

The cap counts interaction starts, not individual FTP commands or TCP lines. JSON v1 integer limits are in traffic_generator/config.py. A local random.Random instance and millisecond offsets define the schedule. A semaphore allows up to four simultaneous interactions, configured to three. Each start waits for both its due offset and the minimum interval since last dispatch. Missed time is never recovered by a catch-up burst. The hard ceiling is five starts per second. The deadline stops new dispatches, with up to four more seconds for pending I/O. Warm-up is idle. Resource guards abort on sampled individual CPU above 33%, memory above 80 MiB, dropped records, disconnection, reconnect or a collection backlog above 40. Polls are discrete and can miss transient conditions.

No new network listener, bind mount, credential handling or background traffic service is required. Do not run concurrent checks or restart services during an experiment.
