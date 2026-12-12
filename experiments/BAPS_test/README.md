# BAPS feasibility experiment

This is a separate, bounded feasibility study of a minimal Budget-Aware
Predictive Sampling controller using the validated chemistry preparation,
physical sample streams, explicit-subspace worker, and resource monitor from
the existing experiments. It covers H10, H12, and H14 in STO-3G with seeds 7
and 11, and compares fixed, nested-geometric, minimal predictive BAPS, and the
existing DDS controller.

Energy references are loaded only during offline evaluation. Cache identity
includes the Hamiltonian, exact determinant signature, solver settings, and
workload identity; timing profiles are measured separately by processor count.
Full-space H14 is intentionally not attempted. Any infeasible or failed
execution remains in the raw records and is reported as such.
