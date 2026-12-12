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
