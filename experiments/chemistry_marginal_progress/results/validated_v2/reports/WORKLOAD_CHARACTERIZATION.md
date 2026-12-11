# Workload characterization

| Workload | Basis | Electrons (all active) | Orbitals (all active) | Qubits | Valid sector dimension | Largest selected determinant dimension | Max solve s | Preparation peak tree MiB | Reference |
|---|---|---|---|---|---|---|---|---|---|
| h12_1m | sto-3g | 12 | 12 | 24 | 853776 | 226080 | 2.0874 | 655.8 | FCI |
| h8_sto | sto-3g | 8 | 8 | 16 | 4900 | 3480 | 0.0671 | 274.6 | FCI |
| h12_sto | sto-3g | 12 | 12 | 24 | 853776 | 70490 | 1.4177 | 463.0 | FCI |
| h10_sto | sto-3g | 10 | 10 | 20 | 63504 | 36099 | 0.3173 | 283.5 | FCI |
| h6_631 | 6-31g | 6 | 12 | 24 | 48400 | 6474 | 0.0874 | 285.5 | FCI |
| h2_631 | 6-31g | 2 | 4 | 8 | 16 | 16 | 0.0113 | 266.2 | FCI |
| h2_sto | sto-3g | 2 | 2 | 4 | 4 | 4 | 0.0026 | 262.3 | FCI |
| h14_1m | sto-3g | 14 | 14 | 28 | 11778624 | 902484 | 10.7002 | 974.3 | CCSD(T) |
| h14_sto | sto-3g | 14 | 14 | 28 | 11778624 | 197100 | 10.6150 | 976.9 | CCSD(T) |

Geometry and basis are retained in every preparation task and measurement. Full molecular orbital spaces are used; there are no frozen cores. H2 is small, H12 medium and H14 large by measured solve time. Large does not mean RAM-bound: selected spaces use much less RAM than preparation.

| Concurrent jobs | Threads/job | Whole-group measured wall s | Aggregate peak MiB | Mean solve slowdown |
|---|---|---|---|---|
| 2 | 2 | 7.643 | 447.6 | 1.087 |
| 3 | 2 | 9.206 | 660.4 | 1.470 |
| 4 | 2 | 9.279 | 865.0 | 1.521 |
| 4 | 8 | 6.227 | 908.9 | 1.607 |

Concurrency wall time includes process initialization, imports and postprocessing; solve slowdown uses only solver timings. Aggregate RSS sums the supervisor and its descendant workers; shared pages can be double-counted. Independent campaign supervisors were not included in this tree.

Shot levels are 100, 1k, 10k, 100k. Batch levels are 25, 100, 500, 2k, 10k where measured; larger chains use the reduced 500/2k/10k design. Sampling seed changes are independent repetitions; timing is not a repeated identical-process benchmark. Numerical initialization occurs outside solve timing.

H16 was rejected by the preflight estimate before state preparation; no smaller workload was substituted. See raw failed worker log. The boundary is for this conservative full-sector simulation method, not a proof that H16 is impossible with other methods.

## Hardware and memory boundary

Intel Core i7-13700HX, 16 physical cores / 24 logical processors, Windows 11, approximately 16 GiB host RAM. The RTX 4060 Laptop GPU reports 8188 MiB via nvidia-smi; it was not used. WMI AdapterRAM truncates this value, so the environment record includes the NVIDIA query. NumPy uses OpenBLAS; per-worker numerical thread limits are set before imports. Heterogeneous P/E core affinity was not controlled.

The cap is 8 GiB with a 512 MiB host-free floor. Largest recorded supervisor-tree RSS was 0.954 GiB. The H16 fixed-sector estimate is 21,738,394,112 bytes (about 20.25 GiB), which exceeds the cap. Memory pressure was not artificially manufactured. Eighteen NH3/CH4/CO/CO2/C2H2/C2H4 basis combinations were surveyed in candidate_survey.json; eight pass the conservative full-sector memory preflight, but were not included in the controlled chain campaign.

## Accuracy-first follow-up

| Million-shot workload | Seeds | Reference | Min discrepancy mHa | Max discrepancy mHa | Max determinant dimension | Max solve s | Within 1.6 mHa of reference |
|---|---|---|---|---|---|---|---|
| h12_1m | 5 | FCI | 0.7147 | 0.7872 | 226080 | 2.087 | 5 |
| h14_1m | 5 | CCSD(T) | 1.3717 | 1.4240 | 902484 | 10.700 | 5 |

One million shots per seed and batch 50,000 were tested without retuning policies. H12 meets chemical accuracy against exact FCI for all five seeds. H14 also lies within 1.6 mHa of CCSD(T), but that approximate reference cannot certify chemical accuracy. This is a separate scientific-accuracy experiment, not additional evidence of a scheduler advantage.

