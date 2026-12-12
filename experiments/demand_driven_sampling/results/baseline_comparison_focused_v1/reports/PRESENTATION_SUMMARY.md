# Presentation summary

## Scope

This is a focused, hypothesis-driven benchmark over HF/STO-3G, stretched N2/STO-3G, C2H2/STO-3G and H12/STO-3G, with seeds 7, 11 and 19. It is not evidence of general superiority across the complete molecular suite.

## Exact-reference final comparison

| Strategy | Success at 1.6 mHa | Median completion (s) | Median processor-hours |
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

## Interpretation

Results are reported without forcing a DDS advantage. HF is retained as a negative control: fixed allocations attain the threshold with substantially lower modeled time than the adaptive literature-inspired baselines in this sample. The harder C2H2 and H12 cases show the value of retaining censored observations and expose cases where fixed baselines fail to attain the exact threshold. DDS Full attains the threshold on all selected exact-reference jobs, but its processor-hours are not uniformly best. The accuracy-matched report includes censored jobs and paired resource differences. Approximate-reference discrepancies are not called chemical accuracy. See `PER_WORKLOAD_COMPARISON.md`, `DDS_SAMPLING_OVERHEAD.md` and `LIMITATIONS.md`.