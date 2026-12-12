# DDS implementation

The implementation is organized into configuration, sampling isolation,
decision rules, subspace representation, state/resource accounting, CPU
selection, a validated-worker adapter and `DDSRunner`. The runner owns the
provider and passes only requested samples into the persistent pool. It uses
the existing molecular Hamiltonian and SQD worker; it does not create random
circuits or inspect reference energies.

The four variants differ only in the three specified flags:

| Variant | Adaptive sampling | Adaptive batch | Adaptive CPU |
|---|---:|---:|---:|
| DDS-Basic | no | no | no |
| DDS-Sampling | yes | no | no |
| DDS-Batch | yes | yes | no |
| DDS-Full | yes | yes | yes |

Candidate subspaces are converted through the validated
`batch_to_ci_strings` bit ordering, deduplicated, sorted and checked with an
actual determinant dimension before solving. Memory preflight occurs before
the subprocess. The subprocess is monitored for aggregate RSS and its measured
solver timing, processor allocation and failure status are retained.

The initial solve uses one processor. Subsequent CPU choices use measured
profile rows when available and the configured `1 + 0.25P` cost. References are
post-execution artifacts only. The runner has explicit limits for shots,
iterations, saturation, stagnation, memory and infeasible expansion.

Reproduce tests with:

```powershell
venv\Scripts\python.exe -m unittest discover -s experiments/demand_driven_sampling/source_code/tests -p 'test_*.py'
```

Run integration and reports with:

```powershell
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.run_integration --names h2_sto --seed 7
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.profile_existing
venv\Scripts\python.exe -m experiments.demand_driven_sampling.source_code.report
```

This task does not claim a complete diverse-molecule or full CPU-profile
campaign. Those measurements remain explicitly pending.
