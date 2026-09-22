# Superseded

This file described an earlier URLLC fix ("R3b": sizing URLLC on its achieved rather than
MCS-implied spectral efficiency). That change was tested on ns-3 on 16 September 2026 and
**reverted**: it raised URLLC's reservation to its 60 % cap, reduced eMBB-1 compliance under stress
from 99.6 % to 68.0 % and total throughput by 35 %, and its apparent URLLC improvement came only from
disturbing eMBB traffic, not from giving URLLC more spectrum (its radio share was unchanged).

The actual causes of URLLC's latency misses, the three fixes that resolved them, and the ns-3 A/B
evidence for each are in [`SCHEDULER_FIXES.md`](SCHEDULER_FIXES.md).
