# Matched transport and policy trials

The controller ran four schedule blocks (31, 47, 83, 31) with eight sequential modes per block. Every trial used 20 mixed interactions across five services, a 30-second deadline, at most five starts/s, concurrency three, no warm-up and 3.5 seconds of cooldown after the sampling loop. Within each block the plan digest matched. The repeated 31 block duplicated the plan, not the timestamps or control-message alignment. The order was fixed. This is a small engineering comparison with possible order and timing effects. All byte figures below sum four runs per row.

|Mode and policy|Telemetry B|Control B|Other telemetry B|Acquisition B|Groups received|Mean CPU %|Mean MiB|
|---|---:|---:|---:|---:|---:|---:|---:|
|A FULL|177801|73166|104635|0|400|5.35|154.65|
|B FULL|120934|73979|46955|0|400|2.71|155.06|
|C FULL|104144|63459|40685|0|400|4.74|154.74|
|D FULL|160757|72552|88205|68346|400|5.08|154.01|
|D SUMMARY_ONLY|104610|72589|32021|0|0|5.57|154.88|
|D FIXED_SUBSET|148273|71870|76403|56518|160|7.23|154.01|
|D RANDOM_BUDGETED|152648|72659|79989|60095|226|5.91|155.73|
|D LOWEST_COST_FIRST|143540|71202|72338|52419|80|7.87|155.63|

CPU and memory are means of the four per-trial means of combined Docker samples. Control includes heartbeats and their acknowledgements. Other telemetry retains all observation-specific headers and receipts. Groups count non-null groups delivered, including five per full record. There were 400 available group opportunities per row. Empty objects and empty gap arrays count as present.

|Selective policy|Requests|Acquisition budget used %|Mean latency ms|Mean absolute estimate error B|Cache hits / misses|TTL removals|
|---|---:|---:|---:|---:|---:|---:|
|D FULL|80|34.17|0.55|26.81|80 / 0|68|
|D SUMMARY_ONLY|0|0.00|—|—|0 / 0|80|
|D FIXED_SUBSET|80|28.26|0.53|23.56|80 / 0|80|
|D RANDOM_BUDGETED|80|30.05|0.54|24.44|80 / 0|79|
|D LOWEST_COST_FIRST|80|26.21|0.50|23.44|80 / 0|78|

Budget denominator is four times 50,000 bytes. Zero misses across 320 queries. No acquisition failed due to expiry. TTL removals are changes in the running node caches and include earlier trials. They cannot measure a single cohort's expiry probability. Earlier cache entries were not purged between trials. The reported latency ends before storage. No retry, negative response or budget violation was recorded in the matrix. Failure paths were exercised separately.

## Interpretation

A used the Phase 3 event object format with Phase 4 control metadata. B packed every full event into a positional tuple. C used the same encoding and combined 80 records into 53 batches (14, 13, 12, 14). Batch envelope overhead was 4,835 bytes before receipts. The decrease from A to B reflects encoding and omission of redundant per-event status, and B to C includes fewer envelope and receipt bytes. Heartbeat counts varied as well.

D SUMMARY_ONLY consumed 466 more bytes than C overall, yet 8,664 fewer after control subtraction. That comparison changes the information received. Even the single-group LOWEST_COST_FIRST configuration used more traffic than B or C. FULL in mode D fetched all five groups but omitted some envelope metadata. It incurred a request and terminal acknowledgement in addition to the value reply. No results establish preservation of classification performance.

The 400 selective summary frames occupied 99,460 B (61,966 B of summary objects). Across 320 acquisitions, requests used 83,728 B, responses 92,029 B and final ACKs 61,621 B. All modes combined used 1,112,707 telemetry bytes including 13,512 B of headers. Service traffic was 53,216 B separately. See [per-trial counters](../benchmarks/phase04/results.json) and [reduced metrics](../benchmarks/phase04/summary.json). To regenerate the reduction run `py -3.11 -m traffic_generator.compare` from the project root.
