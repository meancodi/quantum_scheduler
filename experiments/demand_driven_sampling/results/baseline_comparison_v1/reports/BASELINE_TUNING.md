# Baseline tuning

Tuning data were restricted to the nine exact-FCI development workloads and seeds 7 and 11. The pre-registered candidate grids and frozen choices are in `raw/baseline_tuning.json`; 188 existing characterization rows (69 converged) were available.

Selected configurations: Qonductor chunk 1000, expansion factor 1.5, CPU profile allocation; IBM quantum stage 1000 shots, batch growth 2.0, two classical processors; Pollux sample chunk 1000, maximum four processors, equal discovery/energy weights. These choices are structural, development-only freezes. They were not tuned on held-out workloads and runtime policies do not receive reference energies.
