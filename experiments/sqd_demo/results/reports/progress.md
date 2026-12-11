# Profiling progress

This cumulative report is updated after measured runs. It contains only observed measurements; unavailable indicators are marked explicitly.

## Environment

- Hardware target: Intel Core i7-13700HX, 16 GB RAM, NVIDIA RTX 4060 Laptop GPU.
- Execution mode: CPU by default; local Qiskit Statevector simulator; no cloud credentials or quantum hardware.

## Status

The correctness and profiling suite was executed from `source_code/run_experiments.py`. Raw JSON is stored in `results/raw/`; plots are stored in `results/images/`; the detailed report is `results/reports/profiling_report.md`.

## Measurements completed

- H2 STO-3G correctness: 1,000 shots, 16 unique configurations, 984 duplicates, simulator sampling about 0.0018 s, classical SQD about 0.0031 s, evaluation-only absolute energy error 0.0 in this full small space.
- H2 sample scaling: all 16 configurations were already observed at 100 shots; at 5,000 shots there were 4,984 duplicates.
- H2 batch scaling: requested batch sizes 50–500 were measured; actual determinant dimension stayed at 16 for this tiny workload.
- CPU scaling: allocations 1, 2 and 4 were measured. Calls were only a few milliseconds, so speedup and parallel efficiency are not scientifically interpretable from this run.
- Fixed two-job concurrent run: completed with a measured concurrent wall time recorded in `results/raw/concurrent_workloads.json`.

Generated plots include sample saturation, duplicate growth, marginal discovery, energy evaluation, batch time/memory/energy, CPU time/speedup/efficiency/processor-seconds, energy convergence, and isolated-versus-concurrent execution.

## Measurement limitations

Peak RSS is sampled before and after each call with psutil, so it is a process RSS proxy rather than a high-frequency peak monitor. CPU utilization is process CPU time divided by wall time, not a guarantee of physical-core utilization. Concurrent workload comparison remains a fixed-allocation experiment and does not implement scheduling.
