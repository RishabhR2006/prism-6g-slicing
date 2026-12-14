# Handovers in the 3-cell latency runs

3 cells, inter-site distance 200 m, unloaded probes (32 B every 1 ms). Only the eMBB-1 UEs move (random walk); all other UEs are static. Handovers counted inside the KPI window; 'back within 1 s' is the share of handovers that return a UE to the cell it just left within 1 s (ping-pong). Ranges are over 3 radio profiles x 2 seeds.

| handover rule | UE speed | runs | handovers/s per moving eMBB-1 UE | handovers/s per static UE | back within 1 s | eMBB-1 delivered | URLLC-1 delivered |
|---|---|---|---|---|---|---|---|
| Threshold | static | 6 | 1.3–3.2 | 1.7–3.0 | 56 %–70 % | 99.78 %–100.00 % | 94.17 %–99.96 % |
| Threshold | 30 km/h | 6 | 1.9–3.5 | 1.4–3.0 | 55 %–66 % | 99.88 %–100.00 % | 97.89 %–100.00 % |
| Threshold | 120 km/h | 6 | 3.8–6.5 | 1.4–2.5 | 58 %–69 % | 99.50 %–100.00 % | 97.44 %–100.00 % |
| FixedTtt (110 ms time-to-trigger) | static | 6 | 0.3–0.8 | 0.2–1.2 | 33 %–66 % | 99.70 %–100.00 % | 88.55 %–99.96 % |
| FixedTtt (110 ms time-to-trigger) | 30 km/h | 6 | 0.3–1.3 | 0.5–1.1 | 46 %–57 % | 99.59 %–100.00 % | 89.80 %–99.96 % |
| FixedTtt (110 ms time-to-trigger) | 120 km/h | 6 | 0.3–2.7 | 0.1–1.0 | 40 %–63 % | 99.51 %–99.99 % | 88.50 %–99.76 % |

Paired by radio profile and seed: handovers/s of the eMBB-1 UEs when moving minus the same UEs when static (positive = movement causes handovers).

| handover rule | UE speed | pairs | difference (handovers/s) | pairs with more handovers when moving |
|---|---|---|---|---|
| Threshold | 30 km/h | 6 | -0.8–+1.1 | 4 of 6 |
| Threshold | 120 km/h | 6 | +1.7–+4.3 | 6 of 6 |
| FixedTtt (110 ms time-to-trigger) | 30 km/h | 6 | -0.5–+0.7 | 4 of 6 |
| FixedTtt (110 ms time-to-trigger) | 120 km/h | 6 | +0.0–+2.1 | 5 of 6 |
