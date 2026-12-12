# Extended benchmark configuration

Planned held-out set: 18 workloads × 5 seeds × 10 strategies = 900 primary jobs. The original seven completed primary jobs are reusable after identity/hash validation; the three new baselines require 270 fresh primary jobs. Quantum cost scenarios are 1, 10, and 100 microseconds per shot with 20 ms submission overhead. Accuracy thresholds are 1.6, 5, 10, 25, and 50 mHa. The actual policy snapshot, worker hash, manifest hash, processor choices, memory limit, and sample budget are recorded in the historical benchmark manifest and will be copied into the versioned manifest at launch.

Primary modeled cost is 10 microseconds per shot. Sensitivity replays are only valid for policies whose decisions do not change with quantum cost; changed stage-balanced allocations require scenario-specific execution.
