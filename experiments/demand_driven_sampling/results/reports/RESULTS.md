# DDS integration results

Real molecular subprocess integration results from the available validated checkpoints.

| Variant | Solves | Shots | Termination | Best energy | Measured solver s |
|---|---:|---:|---|---:|---:|
| h12_sto / dds_basic / 7 | 5 | 39000 | solver_failure | -6.432766730902756 | 2.277894 |
| h12_sto / dds_batch / 7 | 6 | 100000 | shot_budget_exhausted | -6.448349667761704 | 3.424590 |
| h12_sto / dds_full / 7 | 6 | 100000 | shot_budget_exhausted | -6.448349667761704 | 3.475543 |
| h12_sto / dds_sampling / 7 | 2 | 4162 | solver_failure | -6.3898841813259 | 1.510693 |
| h2_sto / dds_basic / 7 | 1 | 14000 | no_feasible_expansion | -1.1372838344885023 | 0.012087 |
| h2_sto / dds_batch / 7 | 1 | 18000 | no_feasible_expansion | -1.1372838344885023 | 0.001845 |
| h2_sto / dds_full / 7 | 1 | 18000 | no_feasible_expansion | -1.1372838344885023 | 0.001677 |
| h2_sto / dds_sampling / 7 | 1 | 18000 | no_feasible_expansion | -1.1372838344885023 | 0.001673 |
| h8_sto / dds_basic / 7 | 4 | 85000 | solver_failure | -4.305858316899992 | 1.574093 |
| h8_sto / dds_batch / 7 | 4 | 100000 | shot_budget_exhausted | -4.307078796979577 | 0.060367 |
| h8_sto / dds_full / 7 | 4 | 100000 | shot_budget_exhausted | -4.307078796979577 | 0.069561 |
| h8_sto / dds_sampling / 7 | 4 | 100000 | shot_budget_exhausted | -4.307078796979577 | 0.059900 |

References are used only in this post-execution report. H2 reached only two valid configurations and did not expand; H8 and H12 produced multi-iteration classical expansions. Approximate references, if present in future runs, must be labeled here.

Plots are under `results/images/`. Raw traces and subprocess artifacts are under `results/raw/`.