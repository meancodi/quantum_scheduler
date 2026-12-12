# DDS integration results

Real molecular subprocess integration results using validated checkpoints and newly prepared STO-3G workloads.

| Variant | Solves | Shots | Termination | Best energy | Measured solver s |
|---|---:|---:|---|---:|---:|
| beh2_sto / dds_basic / 7 | 2 | 15000 | no_feasible_expansion | -15.594065377102876 | 0.012333 |
| beh2_sto / dds_batch / 7 | 1 | 41000 | no_feasible_expansion | -15.594382980622498 | 0.007763 |
| beh2_sto / dds_full / 7 | 1 | 31000 | solver_failure | None | 1.394312 |
| beh2_sto / dds_sampling / 7 | 1 | 41000 | no_feasible_expansion | -15.594382980622498 | 0.007339 |
| h12_sto / dds_basic / 7 | 5 | 39000 | solver_failure | -6.432766730902756 | 2.277894 |
| h12_sto / dds_batch / 7 | 6 | 100000 | shot_budget_exhausted | -6.448349667761704 | 3.424590 |
| h12_sto / dds_full / 7 | 6 | 100000 | shot_budget_exhausted | -6.448349667761704 | 3.475543 |
| h12_sto / dds_sampling / 7 | 2 | 4162 | solver_failure | -6.3898841813259 | 1.510693 |
| h2_sto / dds_basic / 7 | 1 | 14000 | no_feasible_expansion | -1.1372838344885023 | 0.012087 |
| h2_sto / dds_batch / 7 | 1 | 18000 | no_feasible_expansion | -1.1372838344885023 | 0.001845 |
| h2_sto / dds_full / 7 | 1 | 18000 | no_feasible_expansion | -1.1372838344885023 | 0.001677 |
| h2_sto / dds_sampling / 7 | 1 | 18000 | no_feasible_expansion | -1.1372838344885023 | 0.001673 |
| h2o_sto / dds_basic / 7 | 2 | 37000 | no_feasible_expansion | -75.0120056596509 | 0.015431 |
| h2o_sto / dds_batch / 7 | 1 | 41000 | solver_failure | None | 1.388179 |
| h2o_sto / dds_full / 7 | 1 | 41000 | solver_failure | None | 1.373836 |
| h2o_sto / dds_sampling / 7 | 1 | 51000 | no_feasible_expansion | -75.0120056596509 | 0.009248 |
| h8_sto / dds_basic / 7 | 4 | 85000 | solver_failure | -4.305858316899992 | 1.574093 |
| h8_sto / dds_batch / 7 | 4 | 100000 | shot_budget_exhausted | -4.307078796979577 | 0.060367 |
| h8_sto / dds_full / 7 | 4 | 100000 | shot_budget_exhausted | -4.307078796979577 | 0.069561 |
| h8_sto / dds_sampling / 7 | 4 | 100000 | shot_budget_exhausted | -4.307078796979577 | 0.059900 |
| lih_sto / dds_basic / 7 | 1 | 6000 | solver_failure | None | 1.319468 |
| lih_sto / dds_batch / 7 | 1 | 41000 | no_feasible_expansion | -7.882196165463042 | 0.008584 |
| lih_sto / dds_full / 7 | 1 | 41000 | no_feasible_expansion | -7.882196165463042 | 0.008310 |
| lih_sto / dds_sampling / 7 | 1 | 41000 | no_feasible_expansion | -7.882196165463042 | 0.007281 |
| n2_sto / dds_basic / 7 | 1 | 37000 | no_feasible_expansion | -107.65001101699235 | 0.030707 |
| n2_sto / dds_batch / 7 | 2 | 83614 | no_feasible_expansion | -107.65140897647206 | 0.070458 |
| n2_sto / dds_full / 7 | 2 | 83614 | no_feasible_expansion | -107.65140897647208 | 0.064695 |
| n2_sto / dds_sampling / 7 | 2 | 73614 | solver_failure | -107.6508669172832 | 1.593304 |
| nh3_sto / dds_basic / 7 | 2 | 45000 | solver_failure | -55.51937654504495 | 1.430476 |
| nh3_sto / dds_batch / 7 | 2 | 57895 | no_feasible_expansion | -55.51953948224501 | 0.020034 |
| nh3_sto / dds_full / 7 | 1 | 47895 | solver_failure | None | 1.403916 |
| nh3_sto / dds_sampling / 7 | 2 | 57895 | no_feasible_expansion | -55.51953948224501 | 0.026311 |

References are used only in this post-execution report. H2 reached only two valid configurations and did not expand; H8 and H12 produced multi-iteration classical expansions. Approximate references, if present in future runs, must be labeled here.

Plots are under `results/images/`. Raw traces and subprocess artifacts are under `results/raw/`.