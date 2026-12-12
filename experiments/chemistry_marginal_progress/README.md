# Chemistry-informed marginal progress scheduling

The current validated implementation is in `source_code/validated/`, within this
experiment. Previous results are preserved. Start with
[the results index](results/validated_v2/reports/INDEX.md) and
[the measured results](results/validated_v2/reports/RESULTS.md).

From `D:\quantum_scheduler`:

```powershell
venv\Scripts\python.exe -m experiments.chemistry_marginal_progress.source_code.validated.run_all
# Rebuild analysis and figures from completed measurements:
venv\Scripts\python.exe -m experiments.chemistry_marginal_progress.source_code.validated.run_all --resume-analysis
```

This executes molecular correctness tests, larger hydrogen-chain workloads, shot/
batch/thread sweeps, real subprocess concurrency, model fitting, tuning, five-seed
held-out and larger-mixture replays, ablations, and an accuracy-first million-shot
follow-up. The default memory guard is 8 GiB, with a host-availability safeguard.
Set `SQD_MEMORY_LIMIT_BYTES` to change the runtime cap.

Results include readable Markdown reports, CSV measurements, PNG/PDF plots,
configuration/seed manifests, checkpoints, logs and raw JSON under
`results/validated_v2/`. Hardware and full package versions are recorded there.
Reference energies are evaluation-only; H14 references are approximate CCSD(T).
All policies share the same numerical worker. Independent validated policy folders
are under `source_code/validated/strategies/`.

Persistent methodology and indicator conventions are in `docs/`. The full original
brief is retained in `configs/comprehensive_request.txt`.

## Demand-driven sampling controller

The reference-free DDS controller is implemented in `source_code/dds.py` as a
policy/state layer over the validated worker. `SamplePool` reveals only an
ordered prefix of a reproducible molecular sample stream. `DDSController`
records cumulative shots, discovery, surplus/utilization, monotone best
energy, determinant dimension, CPU/resource indicators, bounded probes and
explicit termination reasons. It accepts no evaluation reference.

Run its focused checks with:

```powershell
venv\Scripts\python.exe -m unittest experiments.chemistry_marginal_progress.source_code.tests.test_dds
```

## Legacy screening implementation

The commands and description below are retained for historical reproducibility.
Its generic-circuit results do not establish molecular SQD accuracy and should not
be used as the primary evidence for the validated scheduler.

This is an initial screening experiment comparing a chemistry-informed marginal-progress scheduler with six research baselines.

The proposed policy uses only runtime observations: molecule size, unique-configuration discovery rate, observed energy change between SQD calls, measured classical time, modeled quantum shot time and processor allocation. Reference energies are written separately for evaluation and are never passed to scheduler decisions.

Run from this experiment directory:

```powershell
..\..\venv\Scripts\python.exe -m source_code.run_experiment
```

The comparison includes tuned fixed FIFO, stage-balanced, CPU-adaptive, Qonductor-inspired, IBM SQD workflow-inspired, Pollux-inspired, and the proposed policy. The named research baselines are documented as local adaptations because this laptop experiment does not provide Qonductor's cloud control plane, IBM LSF/HPC integration, or Pollux's distributed deep-learning training system.

The experiment reuses SQD code from `experiments/sqd_demo/source_code/shared` and writes raw comparison data to `results/raw/comparison.json`. The scheduling timeline uses explicit modeled quantum time and measured classical time as separate quantities. The largest workload attempted is BeH2/STO-3G with an 8 GiB process-RSS safeguard.
