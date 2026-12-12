# BAPS feasibility benchmark report

## Scope and execution

This report covers the standalone BAPS feasibility run on H10, H12, and H14
STO-3G, seeds 7 and 11. It used the existing physical sample streams and
validated explicit-subspace worker. No held-out workloads or DDS policy
parameters were tuned. Full-space solves were attempted only for H10 and H12;
H14 full-space was not attempted by design.

The run produced 78 incremental discovery records, 12 processor-profile
records, 18 fixed/geometric/BAPS policy runs, and 6 existing-DDS comparison
runs. Raw worker attempts, including the initial canonical-signature failures,
are retained under `results/raw/worker/`.

## Numerical results

| Workload | Full-space dimension | Status | Energy (Ha) | Solver s | Worker wall s | Peak memory |
|---|---:|---|---:|---:|---:|---:|
| H10/STO-3G | 63,504 | converged | -5.2527083337974165 | 0.4858 | 1.7513 | 424 MB |
| H12/STO-3G | 853,776 | converged | -6.452815855316931 | 9.5954 | 10.8893 | 608 MB |

The first full-space attempts failed because the BAPS list order did not match
the worker's canonical sorted-signature convention. The BAPS construction was
corrected and both workloads were rerun successfully; the failed artifacts are
kept and are not counted as successful solves.

## Processor profile

Fresh profiles were measured at 1, 2, 4, and 8 processors for a sampled
subspace of each workload. Median solver seconds were approximately:

| Workload | 1 | 2 | 4 | 8 |
|---|---:|---:|---:|---:|
| H10 | 0.0303 | 0.0285 | 0.0254 | 0.0334 |
| H12 | 0.0840 | 0.0474 | 0.0365 | 0.0404 |
| H14 | 0.2115 | 0.1190 | 0.0780 | 0.0774 |

Worker wall time remained around 1.3–1.5 seconds for these small profiles,
showing that worker overhead dominates the measured numerical kernel at this
scale. Processor-specific profiles are separate from the signature-keyed
energy cache.

## BAPS behavior and oracle headroom

The policy runs completed their bounded ladders without hidden reference input;
offline evaluation is in `results/processed/policy_evaluation.json`. The exact
reference success fraction among evaluated converged rows was 4.55% at the
1.6 mHa threshold. H14 uses an approximate CCSD(T) reference and is reported
as an approximate discrepancy, not exact-FCI accuracy.

The one-shot oracle was not uniformly advantageous in this bounded run: for
the two H10 seed pairs its modeled costs were 4.761 s and 4.163 s versus fixed
costs of 2.236 s and 2.207 s. No valid one-shot or nested oracle target was
available for H12/H14 under the sampled ladders. These are feasibility results,
not evidence of a sampling limitation; configuration-space coverage is only a
descriptive discovery metric.

The four-slot hindsight scheduler replay reduced the six-job serial total of
12.485 s to a 4.028 s makespan. This is an oracle replay comparison, not an
online scheduling result.

## Artifacts

- Raw discovery, profiles, full-space results, policy traces, DDS traces, and cache: `results/raw/`
- Offline metrics: `results/processed/`
- Generated figures: `results/plots/`
- Configuration: `configs/benchmark.json`

The experiment enforces the existing 8 GiB aggregate memory limit and 512 MiB
host reserve through the validated worker adapter. It does not claim a
literature replication or a calibrated production BAPS policy.
