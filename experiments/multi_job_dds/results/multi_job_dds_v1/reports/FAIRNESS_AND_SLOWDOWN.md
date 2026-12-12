# Fairness and slowdown

Slowdown is shared-workload response divided by the same trace run in isolation with the same eight-processor capacity. Per-job slowdown, waiting and source provenance are in `raw/per_job.json`. DDS-Fair uses round robin with no starvation; DDS-CMP adds waiting-age protection.