# SQD validation

The legacy generic H/CX/RY sampler was unrelated to molecular amplitudes. The validated path constructs RHF molecular integrals and a CCSD-amplitude-derived, untruncated UCJ state using ffsim. It samples the fixed alpha/beta particle-number sector. This is noiseless classical simulation, not quantum hardware. Full spaces need nuclear repulsion only, without frozen-core correction.

The addon expects beta bits on the left and alpha bits on the right. Counts are asserted during preparation. Per-spin CI strings are integer-sorted before diagonalization: unsorted arrays can silently give incorrect energies. Selected determinant dimension is the Cartesian product of per-spin string sets, not the raw number of unique bitstrings.

H2 STO-3G and H2 6-31G agree with independently diagonalized FCI within 1e-8 Ha at 100k shots. Both are included in automated integration tests. Full UCJ factorization fixes the earlier two-factor accuracy deficiency. FCI uses the same molecular Hamiltonian but an independent full-sector solve. H14 uses approximate CCSD(T), which is not variational or exact and is less reliable under strong correlation. Its differences are reference discrepancies, not known true energy errors.

Configuration recovery is intentionally bypassed because this ideal simulator conserves particles. No noisy recovery experiment or orbital-optimization feedback is claimed. Occupations are measured, but not fed back into sampling. The initial characterization records convergence=null because addon SCIResult omits it; subsequent workers capture PySCF convergence directly. Null is unknown, not success. Residual norms are not yet recorded.

Official references: [SQD implementation](https://github.com/Qiskit/qiskit-addon-sqd), [IBM tutorial](https://quantum.cloud.ibm.com/docs/en/tutorials/sample-based-quantum-diagonalization), [HPC implementation](https://github.com/Qiskit/qiskit-addon-sqd-hpc). The HPC alternative uses distributed computation; this workstation run uses fixed-sector ffsim and pre-generated paired sample pools.

Final audit: all 263 canonical isolated solve configurations have explicit successful convergence flags. Historical null-flag runs remain in raw storage, but are superseded in analysis. The million-shot follow-up addresses H12 sampling accuracy; its earlier 100k-shot chemical-accuracy failure is not hidden.
