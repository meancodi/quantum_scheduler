# Scheduling policies

- Fixed FIFO: tuned fixed-allocation traces, earliest ready job.
- Stage-Balanced: ready action with minimum absolute log ratio of modeled quantum time to measured processor-weighted classical time.
- CPU-Adaptive: CPU-adaptive fixed-sampling traces, FIFO global order.
- DDS-FIFO: unchanged DDS Full traces, FIFO global order.
- DDS-Fair: unchanged DDS Full traces, work-conserving round robin.
- DDS-CMP: unchanged DDS Full traces, equal-normalized progress minus cost plus waiting-age starvation protection. Progress uses only recorded discovery rate, recent energy gain and subspace growth; references are excluded.

Every decision stores its reason and candidate detail in the raw event log.