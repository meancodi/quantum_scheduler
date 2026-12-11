# IMPLEMENTATION — Chemistry-informed marginal progress scheduling

## Shared execution and workload selection

The experiment reuses `experiments/sqd_demo/source_code/shared` for molecular preparation, PySCF FCI references, Qiskit Statevector sampling, sample-pool accumulation and `qiskit-addon-sqd` diagonalization. Workloads are H2 at 0.74 Å, stretched H2 at 1.40 Å, LiH and BeH2, all STO-3G full-basis laptop-scale cases. The run records active electrons, orbitals, qubits and configuration-space information per workload.

## Proposed metric

After a chemistry-informed pilot, candidate actions are evaluated using:

```text
Utility(action) = expected progress / expected resource cost
expected progress = 0.5 * expected new configurations / maximum valid configurations
                    + 0.5 * recent observed energy improvement / energy scale
expected cost = modeled quantum seconds + processors * measured classical seconds
```

Both progress terms are dimensionless normalized quantities; they are not added in their original units. The energy scale is `max(abs(current estimated energy), 1.0)`, and the configuration scale is the combinatorial maximum for the active space. The 0.5/0.5 weights are an explicit initial screening assumption, not a tuned claim. The policy considers additional sampling, larger classical batches and more CPU allocation. It records candidate utilities, selected action, reason, predicted quantities, observed outcomes and prediction error. It never receives a reference energy or true error.

## Baselines and research adaptations

Each policy is in its own source-code folder:

- `fifo_fixed`: tuned fixed allocation in FIFO arrival order.
- `stage_balanced`: balances modeled quantum and measured classical stage costs.
- `cpu_adaptive`: keeps shots fixed while changing CPU allocation from observed runtime.
- `qonductor`: queue-oriented bounded stage slices. This is a local adaptation, not the cloud orchestration system.
- `ibm_workflow`: quantum/classical workflow-stage alternation. This is a local adaptation, not IBM LSF/HPC integration.
- `pollux_inspired`: goodput-style progress per cost adaptation. It is not a deep-learning Pollux implementation.
- `marginal_progress`: proposed chemistry-informed policy.

The cited source concepts are Qonductor's hybrid quantum/cloud orchestration, IBM's SQD workflow scheduling example, and Pollux's co-adaptive goodput allocation. Their original environments are not available in this local CPU experiment, so the differences are explicit rather than being presented as faithful reproductions.

## Instrumentation

Every action records shots, unique/duplicate/valid/invalid configurations, newly discovered configurations, marginal discovery rate, configuration-space coverage, singleton count, unseen-mass proxy, sampling entropy, requested and utilized configurations, modeled quantum time, simulator time, measured classical time, CPU time, RSS, selected utility and the action decision reason. Unavailable addon indicators such as occupation change and eigensolver residual are `null`.

The scheduler serializes quantum requests on a modeled quantum resource and assigns measured classical intervals to an independent processor availability calendar. Quantum and classical intervals may overlap in the modeled timeline. A separate ThreadPoolExecutor run validates actual classical overlap. The memory safeguard is 8 GiB for process RSS observed around each call. This is a safeguard, not a continuous aggregate child-process monitor. Quantum simulator time, modeled quantum time and classical wall time are separate fields. Jobs terminate on configuration-space exhaustion, configurable progress stagnation, or the safety iteration limit; reference energies are never termination inputs.

## Reproduction

From this experiment directory:

```powershell
..\..\venv\Scripts\python.exe -m unittest discover source_code\tests -v
..\..\venv\Scripts\python.exe -m source_code.run_experiment
..\..\venv\Scripts\python.exe -m source_code.analyze
```

Raw comparison timelines are in `results/raw/comparison.json`; processed summaries, reports and plots are kept under the corresponding results directories.
