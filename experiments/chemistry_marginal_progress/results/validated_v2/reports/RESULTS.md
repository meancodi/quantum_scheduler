# Results

Findings are mixed: the larger-mixture replay trades lower modeled makespan for higher CPU cost. A general resource-efficiency advantage is not established. No claim of research success is forced. These results replace the earlier interpretation based on generic circuits and tiny workloads.

| Policy | Modeled makespan s | Mean error mHa | Processor-s | 1.6 mHa hits / 10 |
|---|---|---|---|---|
| fifo | 2.3322 | 1.4656 | 0.3376 | 9 |
| stage_balanced | 2.3182 | 1.4656 | 0.8720 | 9 |
| cpu_adaptive | 2.4983 | 1.4656 | 0.7924 | 9 |
| qonductor_proxy | 2.2381 | 1.4656 | 0.4794 | 9 |
| ibm_proxy | 2.4526 | 1.4656 | 0.7896 | 9 |
| pollux_proxy | 2.3322 | 1.4656 | 0.3376 | 9 |
| proposed | 2.3182 | 1.4656 | 0.8720 | 9 |
| energy_only | 2.3182 | 1.4656 | 0.8720 | 9 |
| configuration_only | 2.4124 | 1.4656 | 0.7302 | 9 |
| combined | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_shots | 2.2381 | 1.4656 | 0.4794 | 9 |
| no_batch | 2.3322 | 1.4656 | 0.3376 | 9 |
| no_processors | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_global | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_fairness | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_exploration | 2.3182 | 1.4656 | 0.8720 | 9 |
| no_predictor | 2.3182 | 1.4656 | 0.8720 | 9 |

Primary table: two held-out molecules x five seeds, 10 microseconds/shot, simultaneous arrivals. Makespan is modeled; the numerical solver timings underlying it are measured. Equal final accuracy is accompanied by higher proposed CPU cost. Both FIFO and proposed reach chemical accuracy on 9/10 jobs, with H6/6-31G seed 7 censored. All reach 5 mHa. At looser targets the adaptive trajectories can reach useful estimates earlier, but this does not establish a chemical-accuracy resource advantage.

See processed/equal_budget.json for every common-time-budget observation, processed/accuracy.json for target resources and failures, processed/pareto.json for nondominated summary points, and processed/summary.json for paired differences and confidence intervals. Larger-mixture outputs are under processed/large_mixture; H14 uses an approximate CCSD(T) reference and must not be pooled as an exact true-error estimate.

| Workload | Basis | Electrons (all active) | Orbitals (all active) | Qubits | Valid sector dimension | Largest selected determinant dimension | Max solve s | Preparation peak tree MiB | Reference |
|---|---|---|---|---|---|---|---|---|---|
| h12_1m | sto-3g | 12 | 12 | 24 | 853776 | 226080 | 2.0874 | 655.8 | FCI |
| h8_sto | sto-3g | 8 | 8 | 16 | 4900 | 3480 | 0.0671 | 274.6 | FCI |
| h12_sto | sto-3g | 12 | 12 | 24 | 853776 | 70490 | 1.4177 | 463.0 | FCI |
| h10_sto | sto-3g | 10 | 10 | 20 | 63504 | 36099 | 0.3173 | 283.5 | FCI |
| h6_631 | 6-31g | 6 | 12 | 24 | 48400 | 6474 | 0.0874 | 285.5 | FCI |
| h2_631 | 6-31g | 2 | 4 | 8 | 16 | 16 | 0.0113 | 266.2 | FCI |
| h2_sto | sto-3g | 2 | 2 | 4 | 4 | 4 | 0.0026 | 262.3 | FCI |
| h14_1m | sto-3g | 14 | 14 | 28 | 11778624 | 902484 | 10.7002 | 974.3 | CCSD(T) |
| h14_sto | sto-3g | 14 | 14 | 28 | 11778624 | 197100 | 10.6150 | 976.9 | CCSD(T) |

The H16 conservative memory estimate exceeds the 8 GiB cap. 1 failed/limited raw tasks are retained, not omitted. Plots are provided as PNG and PDF.

## Accuracy-first follow-up

| Million-shot workload | Seeds | Reference | Min discrepancy mHa | Max discrepancy mHa | Max determinant dimension | Max solve s | Within 1.6 mHa of reference |
|---|---|---|---|---|---|---|---|
| h12_1m | 5 | FCI | 0.7147 | 0.7872 | 226080 | 2.087 | 5 |
| h14_1m | 5 | CCSD(T) | 1.3717 | 1.4240 | 902484 | 10.700 | 5 |

One million shots per seed and batch 50,000 were tested without retuning policies. H12 meets chemical accuracy against exact FCI for all five seeds. H14 also lies within 1.6 mHa of CCSD(T), but that approximate reference cannot certify chemical accuracy. This is a separate scientific-accuracy experiment, not additional evidence of a scheduler advantage.

## Larger-mixture scheduling

| Policy | Four-job modeled makespan s | Processor-s | Mean reference discrepancy mHa |
|---|---|---|---|
| fifo | 13.8316 | 11.3616 | 4.1443 |
| stage_balanced | 9.6342 | 17.2548 | 4.1443 |
| cpu_adaptive | 14.2904 | 13.0539 | 4.1443 |
| qonductor_proxy | 10.3449 | 13.5710 | 4.1443 |
| ibm_proxy | 14.0716 | 14.5618 | 4.1443 |
| pollux_proxy | 13.8316 | 11.3616 | 4.1443 |
| proposed | 10.9129 | 16.6050 | 4.1443 |

The proposed replay reduces mean makespan by 21.1% versus tuned FIFO, while increasing allocated processor-seconds and retaining equal final energies. No quantum-shot reduction occurs. H14 discrepancies are approximate; this mixed-reference mean is descriptive, not a mean true energy error. Contention is not incorporated into replay durations, so the makespan benefit still requires validation under a live scheduler.

## Paired accuracy-matched comparison

| Target mHa | Both succeeded | Total paired jobs | Proposed - FIFO target time s | Proposed - FIFO target CPU-s |
|---|---|---|---|---|
| 1.6 | 9 | 10 | 0.0673 | 0.2773 |
| 5.0 | 10 | 10 | -0.3389 | 0.2327 |
| 10.0 | 10 | 10 | -0.4433 | 0.2256 |
| 25.0 | 10 | 10 | -1.4082 | 0.0275 |
| 50.0 | 10 | 10 | -1.6210 | -0.1033 |

Negative differences favor proposed. Only mutually successful pairs contribute costs; denominator and censored cases remain visible. These are the two exact-reference held-out molecules, default quantum scenario.

## Equal modeled time budget

| Budget s | Policy | Observed jobs | All jobs | Mean error mHa among observed |
|---|---|---|---|---|
| 1.0 | fifo | 0 | 10 | no completed estimate |
| 1.0 | pollux_proxy | 0 | 10 | no completed estimate |
| 1.0 | proposed | 10 | 10 | 8.2718 |
| 5.0 | fifo | 10 | 10 | 1.4656 |
| 5.0 | pollux_proxy | 10 | 10 | 1.4656 |
| 5.0 | proposed | 10 | 10 | 1.4656 |
| 10.0 | fifo | 10 | 10 | 1.4656 |
| 10.0 | pollux_proxy | 10 | 10 | 1.4656 |
| 10.0 | proposed | 10 | 10 | 1.4656 |

Missing estimates are not zero-error successes.
