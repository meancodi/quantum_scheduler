# DDS progress

## 2026-12-12

- Implemented strict `SampleProvider`/`SamplePool` isolation, DDS decisions,
  subspace construction, state accounting, resource accounting and runner.
- 11 regression tests pass.
- Completed real H2/STO-3G seed-7 subprocess runs for DDS-Basic,
  DDS-Sampling, DDS-Batch and DDS-Full.
- Completed real H8/STO-3G and H12/STO-3G seed-7 runs for all four variants;
  H8 DDS-Full produced four converged solves and H12 DDS-Full produced six,
  including same-pool classical expansion after the 100,000-shot cap.
- Exported 16 initial trace plots and an actual-measurement CPU profile from
  the validated campaign; H8 DDS-Full selected two processors for one profiled
  expansion and one processor elsewhere.
- Each run performed one validated SQD solve. The revealed H2 stream exposed
  only two valid configurations, so no meaningful classical expansion was
  observed; this is recorded as a negative integration result.
- Existing validated checkpoints were not modified; working sample caches and
  raw subprocess artifacts are under this experiment's `results/raw/`.

Remaining initial validation: broader molecular preparation and a dedicated
three-repeat profile on newly selected subspaces. LiH, BeH2, H2O, NH3 and N2
remain pending as documented in `WORKLOAD_STATUS.md`.
