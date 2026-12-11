# Initial numerical validation

Executed with 10,000 shots, two UCJ repetitions, batch size 500, seed 7,
and up to five SQD iterations. UCJ parameters derive from molecular CCSD
amplitudes. Sampling preserves both spin-sector electron counts.

| Workload | SQD total energy (Ha) | FCI error (mHa) | SQD wall time (s) |
|---|---:|---:|---:|
| H2 STO-3G | -1.137283834489 | 0 | 0.009132 |
| H2 6-31G | -1.146514077121 | 5.158468 | 0.013522 |

The larger basis fails chemical accuracy. Increasing shots alone is not yet
established as a remedy; ansatz quality, subspace coverage and refinement need
controlled investigation. No scheduler superiority conclusion is warranted.

Existing experiment audit: its circuit depends on qubit count and random angles,
not molecular amplitudes. Its reported determinant dimension is raw unique count;
its convergence field is unconditionally true. Its memory check samples endpoints
after execution and cannot enforce an aggregate peak budget. Prior speedup claims
are therefore insufficient evidence for accurate chemistry resource scheduling.

Host inspection: 16 physical cores, 24 logical processors, approximately 6 GiB
available RAM at inspection. Endpoint RSS here is not a measured peak.

Official workflow reference:
https://quantum.cloud.ibm.com/docs/en/tutorials/sample-based-quantum-diagonalization

Outstanding: higher-accuracy UCJ validation, substantially larger workload tiers,
continuous memory safeguards, characterization, calibrated prediction, causal
global scheduling, faithful baseline review, accuracy-matched trials and ablations.
