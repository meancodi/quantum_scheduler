# Demand-Driven Sampling (DDS)

This experiment validates DDS against the repository's validated molecular SQD
worker. The runner owns a `SampleProvider`, reveals only requested prefixes to
the `SamplePool`, constructs actual CI subspaces, and invokes the validated
worker through isolated subprocesses. Evaluation references are read only by
the post-run reporting code.

Run focused tests from the repository root:

```powershell
venv\Scripts\python.exe -m unittest discover -s experiments/demand_driven_sampling/source_code/tests -p 'test_*.py'
```

Run a real cached H2 smoke integration:

```powershell
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.run_integration --names h2_sto
```

Prepare the 27-workload molecular catalog without executing DDS strategies:

```powershell
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.prepare_workload_suite
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.validate_workload_suite
```

The preparation suite uses the validated physical-state worker, five one-million-shot
seeds, separate evaluation references, and frozen-core frontier active spaces for
large basis combinations. Results are in `results/reports/DDS_WORKLOAD_SUMMARY.md`
and `DDS_WORKLOAD_VALIDATION.md`; raw checkpoints are under
`results/raw/preparation_suite/checkpoints`.

Run standalone SQD characterization, without DDS policy execution:

```powershell
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.characterize_sqd_workloads --phase all
```

Sampling and classical records are saved under `results/reports`; numerical attempt
artifacts are under `results/raw/characterization_classical`.

Prepare and smoke-test the six-baseline comparison package without launching
the held-out benchmark:

```powershell
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.prepare_baseline_comparison
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.run_literature_baseline_smoke
```

The versioned review package is in `results/baseline_comparison_v1`. It adds
Qonductor-inspired, IBM SQD workflow-inspired, and Pollux-inspired
single-workload adaptations while preserving the four DDS variants and the
historical benchmark. The held-out 900-run extension is intentionally gated
until explicit approval; see `results/baseline_comparison_v1/reports`.
