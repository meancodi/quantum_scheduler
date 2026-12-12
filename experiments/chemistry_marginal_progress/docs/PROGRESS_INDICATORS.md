# Progress indicator registry

M = directly measured; D = derived from measurements; P = prediction/estimate.
Reference energies and true energy errors are evaluation-only and are not indicators.

| Indicator/type | Definition/formula; units | Inputs; overhead | Scheduling use | Limitations/status |
|---|---|---|---|---|
| Molecular characteristics M | Geometry, basis, electrons, orbitals; counts/Angstrom | Molecular object; negligible after preparation | Workload classification | Recorded; no chemistry covariates in current fit |
| Maximum sector D | C(n,Na) C(n,Nb); determinants | n, spin electrons; negligible | Scale/coverage denominator | Full selected active sector only; implemented |
| Sampling saturation D | 1-U/N; dimensionless | Unique count U, shots N; deduplication | Decide whether to sample | Does not imply energy convergence; implemented |
| Unique/duplicate M/D | U, N-U, invalid counts; configurations | Bitstrings; sort/hash cost | Distinguish useful new data | Ideal sampler only; implemented |
| Marginal discovery D | (U2-U1)/(N2-N1); configurations/shot | Nested pools; small once deduplicated | Estimate sample value | Seed variability; computable from characterization |
| Unseen mass P | Singleton count/N; probability | Frequency counts; small | Exploration | Good-Turing-style estimate, no confidence interval; implemented |
| Diversity D | -sum p log p; nats | Empirical frequencies; O(U) | Detect concentration | Sampling-biased entropy; implemented |
| Energy convergence D | best=min valid E; gain=max(0,old best-new E); Ha | Completed energies; negligible | Scientific progress | No oracle; finite subspace bias; implemented |
| Improvement/resource D/P | gain/(weighted quantum time + CPU-s); scaled progress/cost | Observed or predicted costs; small | Rank actions | Exchange weight is policy preference; implemented |
| Configuration utilization D | Selected unique / available unique; empirical selected mass | Selected rows and counts; small | Expand batches | Frequency mass differs from quantum state energy importance; implemented inputs |
| Determinant dimension M | len(alpha strings)*len(beta strings); determinants | Solver basis; negligible | Predict work/memory | Not raw bitstring count; implemented |
| Solver convergence M | PySCF convergence flag; Boolean | Solver kernel; negligible | Reject failed results | Initial runs unknown; audited; implemented |
| Residual M | norm(Hc-Ec); Ha | Extra projected matvec; moderate | Numerical reliability | Not implemented |
| Occupation convergence D | norm(n_t-n_previous); electrons | RDM occupations; already available | Detect stability | Occupations stored; feedback/stopping not implemented |
| CPU scaling D | S(p)=T1/Tp, efficiency=S/p | Fixed-space timings; profiling overhead | Thread selection | OS/P-E-core noise and short calls; implemented offline |
| Memory M/P | Aggregate RSS bytes; estimate=128*sector+512MiB | psutil and dimensions; 20ms polling | Admission/termination | Shared-page overcount; conservative heuristic; implemented |
| Contention/fairness M/D | Solve slowdown, waiting, Jain completion index | Real concurrent timing or replay; low | Aging/global priority | Completion-time equality is not slowdown fairness; partially implemented |
| Quantum/classical coordination D | Stage overlap/utilization, queue waits; seconds/fraction | Event log; low | Avoid idle resources | Quantum duration modeled; implemented |
| Predictive progress/cost P | NNLS gain and log-linear time | H8 tuning measurements; inexpensive fit | Candidate utility | Poor extrapolation; implemented and evaluated |
| Stopping D/P | Grid, iteration and processor budget exhaustion | Action history and budget; negligible | Safe termination | Not evidence of scientific convergence; implemented |
| Confidence stopping P | Stable energy plus sampling/subspace probes and uncertainty | Repeated probes; potentially high | Stop with calibrated confidence | Deferred; never substituted by reference threshold |

Candidate indicators remain in this registry even when not implemented or not useful.
No advanced predictor should enter policy decisions without separate tuning and held-out validation.

## DDS controller implementation

`source_code/dds.py` implements the DDS definitions directly: the last-three-
chunk discovery rate is shot weighted; progress is `max(0, previous_best -
current)` and is expressed in mHa for thresholds; surplus and utilization use
actual valid selected configurations; and expansion efficiency is populated
only for same-pool expansions. Saturation and stagnation are recorded
separately, so sampling novelty is never treated as scientific progress.
