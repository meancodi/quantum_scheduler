# Standalone SQD workload characterization

This phase used prepared physical molecular streams and the explicit-subspace numerical worker. No DDS strategies or policy tuning were executed. Sampling used incremental histograms over mmap-backed streams.

Sampling records: 1305. Classical attempt records: 236; completed numerical solves: 93.

## Interpretation

Configuration-space coverage is reported descriptively; a low percentage does not establish a sampling limitation or scientific convergence. The energy-improvement table below uses additional-shot comparisons at fixed requested batch values where the existing records support them. The dimension-driven set is labeled classical-subspace-limited because its measured explicit solve cost grows with determinant dimension; no memory-preflight rejection occurred in this grid.

Lowest-coverage workloads (descriptive only): c2h2_631, c2h2_sto, c2h4_631, c2h4_sto, ch4_631, co2_631, co2_sto, co_631, h12_sto, h14_sto, h2o_631, hf_631, n2_631, nh3_631.

Classical-subspace-limited candidates (dimension-driven in this grid): co_631, co_sto, co_stretched_sto, h10_sto, h2o_631, h8_sto.

Memory-preflight-limited candidates: none.

Exact-reference errors and approximate-reference discrepancies are stored and plotted separately.

## Additional-shot energy comparisons

These are controlled requested-batch comparisons, not convergence claims. A positive value means the later-shot energy is lower.

| Workload | Batch | First shots | Last shots | First energy | Last energy | Improvement (Ha) |
|---|---:|---:|---:|---:|---:|---:|
| beh2_sto | 25 | 1000 | 1000000 | -15.5898727694 | -15.5947342660 | 4.861e-03 |
| beh2_sto | 100 | 1000 | 1000000 | -15.5898727694 | -15.5951607801 | 5.288e-03 |
| beh2_sto | 500 | 1000 | 1000000 | -15.5898727694 | -15.5951607801 | 5.288e-03 |
| beh2_sto | 2000 | 1000 | 1000000 | -15.5898727694 | -15.5951607801 | 5.288e-03 |
| beh2_sto | 10000 | 1000 | 1000000 | -15.5898727694 | -15.5951607801 | 5.288e-03 |
| co_sto | 25 | 1000 | 1000000 | -111.3253812977 | -111.3174376248 | -7.944e-03 |
| co_sto | 100 | 1000 | 1000000 | -111.3425613478 | -111.3568907014 | 1.433e-02 |
| co_sto | 500 | 1000 | 1000000 | -111.3425613478 | -111.3631219306 | 2.056e-02 |
| co_sto | 2000 | 1000 | 1000000 | -111.3425613478 | -111.3631862538 | 2.062e-02 |
| co_sto | 10000 | 1000 | 1000000 | -111.3425613478 | -111.3631862538 | 2.062e-02 |
| co_stretched_sto | 25 | 1000 | 1000000 | -111.1249526187 | -111.1173435200 | -7.609e-03 |
| co_stretched_sto | 100 | 1000 | 1000000 | -111.1760136156 | -111.1642390968 | -1.177e-02 |
| co_stretched_sto | 500 | 1000 | 1000000 | -111.1765579640 | -111.1882653348 | 1.171e-02 |
| co_stretched_sto | 2000 | 1000 | 1000000 | -111.1765579640 | -111.1890860314 | 1.253e-02 |
| co_stretched_sto | 10000 | 1000 | 1000000 | -111.1765579640 | -111.1890860314 | 1.253e-02 |
| h10_sto | 25 | 1000 | 1000000 | -5.1351668853 | -5.1652394727 | 3.007e-02 |
| h10_sto | 100 | 1000 | 1000000 | -5.2076299260 | -5.2160857874 | 8.456e-03 |
| h10_sto | 500 | 1000 | 1000000 | -5.2091214542 | -5.2454223273 | 3.630e-02 |
| h10_sto | 2000 | 1000 | 1000000 | -5.2091214542 | -5.2516858049 | 4.256e-02 |
| h10_sto | 10000 | 1000 | 1000000 | -5.2091214542 | -5.2526205960 | 4.350e-02 |
| h2_sto | 25 | 1000 | 1000000 | -1.1372838345 | -1.1372838345 | 0.000e+00 |
| h2_sto | 100 | 1000 | 1000000 | -1.1372838345 | -1.1372838345 | 0.000e+00 |
| h2_sto | 500 | 1000 | 1000000 | -1.1372838345 | -1.1372838345 | 0.000e+00 |
| h2_sto | 2000 | 1000 | 1000000 | -1.1372838345 | -1.1372838345 | 0.000e+00 |
| h2_sto | 10000 | 1000 | 1000000 | -1.1372838345 | -1.1372838345 | 0.000e+00 |
| h2o_sto | 25 | 1000 | 1000000 | -75.0000184664 | -75.0120056597 | 1.199e-02 |
| h2o_sto | 100 | 1000 | 1000000 | -75.0000184664 | -75.0121591680 | 1.214e-02 |
| h2o_sto | 500 | 1000 | 1000000 | -75.0000184664 | -75.0121591680 | 1.214e-02 |
| h2o_sto | 2000 | 1000 | 1000000 | -75.0000184664 | -75.0121591680 | 1.214e-02 |
| h2o_sto | 10000 | 1000 | 1000000 | -75.0000184664 | -75.0121591680 | 1.214e-02 |
| h8_sto | 25 | 1000 | 1000000 | -4.2649789337 | -4.2726700241 | 7.691e-03 |
| h8_sto | 100 | 1000 | 1000000 | -4.2783710682 | -4.3004080937 | 2.204e-02 |
| h8_sto | 500 | 1000 | 1000000 | -4.2783710682 | -4.3074816612 | 2.911e-02 |
| h8_sto | 2000 | 1000 | 1000000 | -4.2783710682 | -4.3075529622 | 2.918e-02 |
| h8_sto | 10000 | 1000 | 1000000 | -4.2783710682 | -4.3075529622 | 2.918e-02 |
| h8_sto | 20000 | 1000 | 1000000 | -4.2783710682 | -4.3075529622 | 2.918e-02 |
| h8_sto | 50000 | 1000 | 1000000 | -4.2783710682 | -4.3075529622 | 2.918e-02 |
| lih_sto | 25 | 1000 | 1000000 | -7.8816675517 | -7.8823882001 | 7.206e-04 |
| lih_sto | 100 | 1000 | 1000000 | -7.8816675517 | -7.8823882001 | 7.206e-04 |
| lih_sto | 500 | 1000 | 1000000 | -7.8816675517 | -7.8823882001 | 7.206e-04 |
| lih_sto | 2000 | 1000 | 1000000 | -7.8816675517 | -7.8823882001 | 7.206e-04 |
| lih_sto | 10000 | 1000 | 1000000 | -7.8816675517 | -7.8823882001 | 7.206e-04 |
| lih_stretched_sto | 25 | 1000 | 1000000 | -7.8306797857 | -7.8311479972 | 4.682e-04 |
| lih_stretched_sto | 100 | 1000 | 1000000 | -7.8306797857 | -7.8311479972 | 4.682e-04 |
| lih_stretched_sto | 500 | 1000 | 1000000 | -7.8306797857 | -7.8311479972 | 4.682e-04 |
| lih_stretched_sto | 2000 | 1000 | 1000000 | -7.8306797857 | -7.8311479972 | 4.682e-04 |
| lih_stretched_sto | 10000 | 1000 | 1000000 | -7.8306797857 | -7.8311479972 | 4.682e-04 |

Raw numerical attempts are under `results/raw/characterization_classical`; sampling and classical JSON records are under `results/reports`.
