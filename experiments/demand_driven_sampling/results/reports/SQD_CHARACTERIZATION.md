# Standalone SQD workload characterization

This phase used prepared physical molecular streams and the explicit-subspace numerical worker. No DDS strategies or policy tuning were executed. Sampling used incremental histograms over mmap-backed streams.

Sampling records: 1215. Classical attempt records: 196; completed numerical solves: 66.

## Interpretation

Workloads in the sampling-limited set have less than 1% configuration-space coverage after one million shots; this is a sampling diagnostic, not evidence of scientific convergence. The dimension-driven set is labeled classical-subspace-limited because its measured explicit solve cost grows with determinant dimension; no memory-preflight rejection occurred in this grid.

Sampling-limited candidates: c2h2_631, c2h2_sto, c2h4_631, c2h4_sto, ch4_631, co2_631, co2_sto, h12_sto, h14_sto, h2o_631, hf_631, n2_631, nh3_631.

Classical-subspace-limited candidates (dimension-driven in this grid): co_sto, co_stretched_sto, h2o_631, h8_sto.

Memory-preflight-limited candidates: none.

Exact-reference errors and approximate-reference discrepancies are stored and plotted separately.

Raw numerical attempts are under `results/raw/characterization_classical`; sampling and classical JSON records are under `results/reports`.
