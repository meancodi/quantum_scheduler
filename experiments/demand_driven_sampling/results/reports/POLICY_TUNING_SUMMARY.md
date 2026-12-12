# DDS comparison policy tuning

Development workloads: h2_sto, lih_sto, lih_stretched_sto, beh2_sto, h2o_sto, co_sto, co_stretched_sto, h8_sto, h10_sto, h2o_631, co_631; seeds: 7 and 11. Held-out workloads were not inspected.

Selected fixed allocation: 100000 shots, batch 10000, CPU 8; all 18 exact-FCI development pairs were classified.

Selected DDS surplus factor: 1.0; alpha sensitivity covered 3 choices with exact-FCI accuracy separated from approximate-reference discrepancies.

The fixed-allocation grid contained 80 candidates; every candidate had all 18 workload-seed pairs evaluated or explicitly classified. Seed-11 characterization added 144 allocation records.

CPU scaling used 45 processor medians across 9 leave-one-subspace-out cases; the two added large-basis spaces were H2O/6-31G and CO/6-31G.

The fixed and stage selections use exact-reference development characterization records only. Approximate references and held-out results were excluded.
