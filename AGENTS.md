# Persistent development conventions

Work inside `experiments/<name>/source_code` and `experiments/<name>/results`.
The current authorized experiment is `chemistry_marginal_progress`; improve it
in place. Do not create another experiment to replace it without user direction.
Keep previous results intact. Version improved measurements separately.

All strategies must share Hamiltonian preparation, physical molecular sampling,
diagonalization and resource monitoring. Never use arbitrary random circuits as
chemistry samples. Do not reward worsening variational energies. Keep oracle
energies exclusively in post-execution evaluation. Label approximate references.

Separate measured solver/simulator timing from predicted costs and modeled quantum
or scheduling timing. Keep failed, timed-out and censored observations. Record
seeds, configuration, dependencies, resource limits and result locations. Validate
small exact energies before expensive experiments. Use independent held-out
molecules and paired seeds; tune only on designated tuning workloads.

Use subprocess isolation for numerical thread allocations. Respect the 8 GiB
configurable cap and current host availability. Never manufacture workload cost
with delays or unrelated calculations. Preserve raw artifacts on resume and do
not replace cached wall times with cache lookup times.

Run the existing experiment tests and validated event/numerical tests after edits.
Keep the experiment README and `docs/` progress, indicator, design and experiment
registries current. Document unsupported features and negative results honestly.
Do not claim a literature replication when only a local heuristic was implemented.
