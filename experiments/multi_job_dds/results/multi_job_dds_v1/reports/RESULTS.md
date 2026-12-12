# Multi-job DDS results

This is a focused discrete-event replay over HF, stretched N2, C2H2 and H12 with seeds 7 and 11. Quantum execution is modeled; classical durations are measured isolated worker wall times.

| Strategy | Mean makespan (s) | Mean job completion (s) | Mean shots | Mean processor-hours | Mean slowdown |
|---|---:|---:|---:|---:|---:|
| fixed_fifo | 5.008 | 3.674 | 266667 | 0.008861 | 1.438 |
| stage_balanced | 4.968 | 3.652 | 266667 | 0.008773 | 1.440 |
| cpu_adaptive | 14.678 | 9.553 | 266667 | 0.017013 | 1.107 |
| dds_fifo | 29.101 | 16.781 | 1220492 | 0.021714 | 1.041 |
| dds_fair | 28.540 | 17.039 | 1220492 | 0.021714 | 1.074 |
| dds_cmp | 30.598 | 17.696 | 1220492 | 0.021714 | 1.099 |

## Chemical accuracy

| Strategy | Attained jobs at 1.6 mHa | All-jobs group runs |
|---|---:|---:|
| fixed_fifo | 6/16 | 0/6 |
| stage_balanced | 6/16 | 0/6 |
| cpu_adaptive | 6/16 | 0/6 |
| dds_fifo | 16/16 | 6/6 |
| dds_fair | 16/16 | 6/6 |
| dds_cmp | 16/16 | 6/6 |

A negative or inconclusive result is valid: the scheduler does not claim universal improvement.