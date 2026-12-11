# Implementation

All changes are inside the existing chemistry_marginal_progress experiment, under source_code/validated and results/validated_v2. Legacy data and commands remain available for historical comparison; they are not scientific validation evidence for this version. All seven policies and ablations call the same numerical worker and causal simulator.

worker.py prepares Hamiltonians and physical sample pools, then performs fixed-subspace SQD. supervisor.py isolates numerical libraries in subprocesses with thread environment variables set before imports, hashes task configurations, writes logs/status/memory traces, and resumes completed tasks. Default memory guard is 8 GiB, configurable via SQD_MEMORY_LIMIT_BYTES, with a 512 MiB host-free floor. Preparation uses a conservative 128 bytes per sector determinant plus 512 MiB estimate; available RAM can reduce the preparation cap.

events.py serializes one quantum resource and reserves classical CPUs and 1 GiB per running solve. The reservation is conservative against measured worker footprints, not a learned memory prediction. Results become visible only at completion. Quantum and classical stages overlap across jobs. References are read only by evaluate.py after the replay returns. Source hashes are recorded for later tasks; initial tasks predate that field and their null convergence status remains visible.

No future booking of processors occurs. Identical (shots,batch) actions cannot be repeated with different processors. Convergence is never inferred from stagnation alone: termination records grid exhaustion, budget limits, iteration limit, resource failure or solver failure. Confidence-based scientific stopping remains deliberately unasserted. The default limit is 10, configurable in the simulator.

Final audit: all 263 canonical isolated solve configurations have explicit successful convergence flags. Historical null-flag runs remain in raw storage, but are superseded in analysis. The million-shot follow-up addresses H12 sampling accuracy; its earlier 100k-shot chemical-accuracy failure is not hidden.
