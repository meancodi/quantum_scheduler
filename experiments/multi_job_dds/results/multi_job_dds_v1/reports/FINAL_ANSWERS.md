# Multi-job DDS final answers

These answers describe the 36 simultaneous-arrival experiments and the two-seed, four-workload replay. Quantum execution is modeled and classical times are measured isolated-worker times unless explicitly labeled as the concurrent validation.

1. DDS improves multi-job accuracy attainment at the strict thresholds. At 1.6 mHa, DDS-FIFO/Fair/CMP attain 16/16 jobs; Fixed FIFO, Stage-Balanced and CPU-Adaptive attain 6/16. At 5 mHa the corresponding counts are 16/16 versus 13/16. At 10 mHa all strategies attain 16/16.

2. DDS-CMP does not reduce makespan relative to DDS-FIFO: mean makespan is 30.598 s versus 29.101 s, a 5.1% increase.

3. DDS-CMP does not improve mean job completion time: 17.696 s versus 16.781 s for DDS-FIFO, a 5.5% increase.

4. DDS-CMP does not outperform simple fair sharing in this replay: mean makespan is 30.598 s versus 28.540 s for DDS-Fair, and mean completion is 17.696 s versus 17.039 s.

5. DDS-CMP does not reduce total quantum samples relative to DDS-FIFO because both use the same unchanged DDS Full traces: mean total shots are 1,220,493. Fixed FIFO uses 266,667 mean shots, but attains strict chemical accuracy less often.

6. DDS-CMP does not reduce processor-hours relative to DDS-FIFO: both average 0.021714 processor-hours. Fixed FIFO averages 0.008861 processor-hours, but has lower strict accuracy attainment.

7. DDS-CMP has lower mean quantum utilization than DDS-FIFO (0.495 versus 0.520) and lower classical utilization (0.317 versus 0.333). It therefore does not improve utilization in this configuration.

8. DDS-CMP does not consistently prevent slowdown. In the representative four-job seed-7 replay, HF remains at 1.000× under both DDS-CMP and DDS-FIFO, but H12 rises to 1.295× under DDS-CMP versus 1.128× under DDS-FIFO. DDS-Fair leaves HF at 1.000× and H12 at 1.093×.

9. At matched 10 mHa accuracy, fixed/stage allocations complete the workload groups faster than DDS because they use much smaller subspaces and already attain that relaxed threshold. At 1.6 mHa, fixed/stage all-jobs completion is censored while DDS completes all groups; comparisons therefore retain censoring rather than treating early failure as speed.

10. The strict-accuracy improvement arises from DDS intra-job adaptation and larger sampled determinant spaces. No measured benefit is attributable to DDS-CMP global prioritization here: DDS-CMP, DDS-Fair and DDS-FIFO use identical DDS traces, and CMP ordering is worse than both alternatives on makespan and mean completion.

## Concurrent validation

Two actual validated worker subprocesses using HF and H12 ran with two threads each. Concurrent wall time was 2.142 s; isolated wall times were 1.758 s (HF) and 2.040 s (H12), giving contention slowdowns of 1.165× and 1.049×. Quantum execution remained modeled in the discrete-event experiment.
