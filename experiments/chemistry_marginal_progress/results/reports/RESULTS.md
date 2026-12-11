# RESULTS — Chemistry-informed marginal progress scheduling

## Methodology

Seven strategies were compared over two repetitions and six workloads: H2 at equilibrium, stretched H2, LiH, BeH2, H2O and N2 in STO-3G. Each job was allowed up to six adaptive iterations with configurable saturation/stagnation termination, a four-processor limit, an 8 GiB RSS safeguard and a modeled quantum cost of 0.0005 seconds per shot. Reference energies were evaluation-only.

## Comparison

| Strategy | Repetitions | Workloads | Mean makespan (s) | Mean shots/job | Mean processor-seconds/job | Max evaluation-only error |
|---|---:|---:|---:|---:|---:|---:|
| chemistry_marginal_progress | 2 | 6 | 3.778851 | 1250.0 | 0.108020 | 1.5877891897379186 |
| cpu_adaptive | 2 | 6 | 7.031700 | 2333.3 | 0.109731 | 0.8856388971726119 |
| ibm_sqd_workflow_adaptation | 2 | 6 | 4.279281 | 1416.7 | 0.105370 | 1.2491996960217193 |
| pollux_inspired | 2 | 6 | 3.924954 | 1300.0 | 0.103451 | 1.4916999173086083 |
| qonductor_adaptation | 2 | 6 | 4.934903 | 1633.3 | 0.111780 | 1.2482007914216808 |
| stage_balanced | 2 | 6 | 4.341133 | 1433.3 | 0.108526 | 0.9019043078361051 |
| tuned_fixed_fifo | 2 | 6 | 7.036367 | 2333.3 | 0.122068 | 0.8856388971726119 |

Completed runs: 14; failed runs: 0.

## Interpretation

The proposed policy and every baseline used the same shared SQD execution path and event-based resource model. Quantum requests are serialized on a modeled quantum resource while classical intervals are assigned against an independent processor calendar; these stages can overlap in the modeled timeline. Actual classical concurrency is validated separately in `raw/real_concurrency_validation.json`.

The current proposed policy uses fewer resources than fixed FIFO, but its maximum evaluation-only error is higher. It therefore does not yet demonstrate a fair accuracy-comparable win. Any resource advantage must be assessed on an accuracy-matched subset or under equal resource budgets.

The full strategy adaptations and their provenance are documented in `IMPLEMENTATION.md`. Qonductor, IBM workflow scheduling and Pollux are explicitly labeled adaptations because their original cloud/HPC or distributed-learning environments are not available here.

## Limitations

N2 is the largest workload in this run and remained below the 8 GiB process-RSS safeguard. Invalid configurations, orbital-occupation convergence and eigensolver residuals are recorded where the current addon API exposes them; unavailable values remain null. CPU timing is noisy for millisecond-scale calls. The model is not yet a production process scheduler, and real-concurrency validation covers two H2 jobs only.

Plots are in `results/images/` and raw strategy timelines are in `results/raw/comparison.json`.

## Molecule-wise resource table

| Molecule | Strategy | Mean shots/job | Mean final estimated energy |
|---|---|---:|---:|
| BeH2 | chemistry_marginal_progress | 1750.0 | -15.460007619 |
| BeH2 | cpu_adaptive | 3000.0 | -15.461049797 |
| BeH2 | ibm_sqd_workflow_adaptation | 1750.0 | -15.594982501 |
| BeH2 | pollux_inspired | 1650.0 | -15.589785566 |
| BeH2 | qonductor_adaptation | 2100.0 | -15.591662854 |
| BeH2 | stage_balanced | 2200.0 | -15.591297866 |
| BeH2 | tuned_fixed_fifo | 3000.0 | -15.461049797 |
| H2O | chemistry_marginal_progress | 1750.0 | -74.791504007 |
| H2O | cpu_adaptive | 3000.0 | -74.801383149 |
| H2O | ibm_sqd_workflow_adaptation | 1750.0 | -74.791504007 |
| H2O | pollux_inspired | 1800.0 | -74.742997532 |
| H2O | qonductor_adaptation | 2100.0 | -74.797172902 |
| H2O | stage_balanced | 1800.0 | -74.796893020 |
| H2O | tuned_fixed_fifo | 3000.0 | -74.801383149 |
| H2_0.74A | chemistry_marginal_progress | 500.0 | -1.137283834 |
| H2_0.74A | cpu_adaptive | 1000.0 | -1.137283834 |
| H2_0.74A | ibm_sqd_workflow_adaptation | 750.0 | -1.137283834 |
| H2_0.74A | pollux_inspired | 600.0 | -1.137283834 |
| H2_0.74A | qonductor_adaptation | 700.0 | -1.137283834 |
| H2_0.74A | stage_balanced | 400.0 | -1.137283834 |
| H2_0.74A | tuned_fixed_fifo | 1000.0 | -1.137283834 |
| H2_1.40A | chemistry_marginal_progress | 500.0 | -1.015468249 |
| H2_1.40A | cpu_adaptive | 1000.0 | -1.015468249 |
| H2_1.40A | ibm_sqd_workflow_adaptation | 750.0 | -1.015468249 |
| H2_1.40A | pollux_inspired | 600.0 | -1.015468249 |
| H2_1.40A | qonductor_adaptation | 700.0 | -1.015468249 |
| H2_1.40A | stage_balanced | 400.0 | -1.015468249 |
| H2_1.40A | tuned_fixed_fifo | 1000.0 | -1.015468249 |
| LiH | chemistry_marginal_progress | 1750.0 | -7.882324379 |
| LiH | cpu_adaptive | 3000.0 | -7.882324379 |
| LiH | ibm_sqd_workflow_adaptation | 1750.0 | -7.882324379 |
| LiH | pollux_inspired | 1800.0 | -7.882324379 |
| LiH | qonductor_adaptation | 2100.0 | -7.882324379 |
| LiH | stage_balanced | 2200.0 | -7.882324379 |
| LiH | tuned_fixed_fifo | 3000.0 | -7.882324379 |
| N2 | chemistry_marginal_progress | 1250.0 | -106.235628005 |
| N2 | cpu_adaptive | 3000.0 | -107.150118898 |
| N2 | ibm_sqd_workflow_adaptation | 1750.0 | -106.955383977 |
| N2 | pollux_inspired | 1350.0 | -106.456019127 |
| N2 | qonductor_adaptation | 2100.0 | -106.957919094 |
| N2 | stage_balanced | 1600.0 | -107.130270019 |
| N2 | tuned_fixed_fifo | 3000.0 | -107.150118898 |

Maximum observed process RSS: 227.53 MiB. This is below the configured 8 GiB safeguard; it is not a proof that larger workloads are safe.

Plots are in `results/images/` and raw strategy timelines are in `results/raw/comparison.json`.
