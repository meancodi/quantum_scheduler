# DDS baseline comparison

This focused, hypothesis-driven benchmark covers 120 workload-seed-strategy pairs. It is not a comprehensive evaluation across the full molecular suite. Exact FCI and approximate CCSD(T) references are separated.

| Strategy | Exact success at 1.6 mHa | Median completion (s) | Median processor-hours |
|---|---:|---:|---:|
| tuned_fixed_allocation | 0.500 | 2.666 | 0.003182 |
| stage_balanced_allocation | 0.500 | 2.652 | 0.003117 |
| cpu_adaptive_fixed_sampling | 0.500 | 7.532 | 0.004603 |
| qonductor_inspired_allocation | 0.583 | 56.386 | 0.037958 |
| ibm_sqd_workflow_inspired | 0.583 | 61.059 | 0.014998 |
| pollux_progress_inspired | 0.583 | 60.360 | 0.014690 |
| dds_basic | 0.917 | 14.775 | 0.002718 |
| dds_sampling | 0.917 | 12.112 | 0.002832 |
| dds_batch | 1.000 | 10.887 | 0.002266 |
| dds_full | 1.000 | 10.400 | 0.005183 |

These are descriptive aggregates; no positive outcome is assumed. Full machine-readable metrics are in `processed/complete_metrics.json`.