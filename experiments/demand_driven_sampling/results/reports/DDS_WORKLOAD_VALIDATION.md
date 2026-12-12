# DDS workload validation

Validated 29/29 workloads. Every checkpoint has five memory-mapped sample streams of 1,000,000 shots, validated particle counts, and a separate evaluation reference.

The active/runtime Hamiltonian offset check compares the runtime active-space HF determinant energy with an independently recomputed PySCF RHF energy; acceptance tolerance is 1e-7 Ha.

| Workload | Status | Determinants | Max offset error (Ha) | Reference |
|---|---|---:|---:|---|
| h2_sto | valid | 4 | 2.220e-16 | FCI |
| lih_sto | valid | 225 | 1.066e-14 | FCI |
| lih_stretched_sto | valid | 225 | 0.000e+00 | FCI |
| beh2_sto | valid | 1225 | 0.000e+00 | FCI |
| h2o_sto | valid | 441 | 2.842e-14 | FCI |
| co_sto | valid | 14400 | 8.527e-14 | FCI |
| co_stretched_sto | valid | 14400 | 4.263e-14 | FCI |
| h8_sto | valid | 4900 | 3.553e-15 | FCI |
| h2o_631 | valid | 1656369 | 7.105e-14 | CCSD(T) |
| hf_sto | valid | 36 | 1.421e-14 | FCI |
| hf_631 | valid | 213444 | 4.263e-14 | FCI |
| hf_stretched_sto | valid | 36 | 4.263e-14 | FCI |
| nh3_sto | valid | 3136 | 0.000e+00 | FCI |
| nh3_631 | valid | 4008004 | 4.263e-14 | CCSD(T) |
| ch4_sto | valid | 15876 | 2.842e-14 | FCI |
| ch4_631 | valid | 4008004 | 3.553e-14 | CCSD(T) |
| n2_sto | valid | 14400 | 2.842e-14 | FCI |
| n2_631 | valid | 11778624 | 0.000e+00 | CCSD(T) |
| n2_stretched_sto | valid | 14400 | 1.421e-14 | FCI |
| co2_sto | valid | 1002001 | 8.527e-14 | CCSD(T) |
| co2_631 | valid | 11778624 | 2.842e-14 | CCSD(T) |
| c2h2_sto | valid | 627264 | 2.842e-14 | FCI |
| c2h2_631 | valid | 11778624 | 1.421e-14 | CCSD(T) |
| c2h4_sto | valid | 9018009 | 0.000e+00 | CCSD(T) |
| c2h4_631 | valid | 11778624 | 0.000e+00 | CCSD(T) |
| h12_sto | valid | 853776 | 3.553e-15 | FCI |
| h14_sto | valid | 11778624 | 3.553e-15 | CCSD(T) |
| h10_sto | valid | 63504 | 5.329e-15 | FCI |
| co_631 | valid | 11778624 | 8.527e-14 | CCSD(T) |
