# Baseline implementation

Added `source_code/literature_baselines.py` with `QonductorInspiredRunner`, `IBMWorkflowInspiredRunner`, and `PolluxInspiredRunner`. They share `BaselineRunner`, `SampleProvider`, `SamplePool`, `WorkerAdapter`, explicit determinant strings, preflight memory checks, subprocess thread limits, and `RunState` resource accounting. The benchmark strategy registry now contains ten strategies, while the four DDS variants and their decision code are unchanged.

`benchmark.py` supports `DDS_BENCHMARK_ROOT`, so the extended benchmark can be written to a versioned results directory without touching historical raw data. No held-out execution was launched in this phase.
