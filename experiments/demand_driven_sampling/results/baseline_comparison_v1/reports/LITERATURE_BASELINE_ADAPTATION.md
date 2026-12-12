# Literature baseline adaptations

Sources: [Qonductor paper](https://doi.org/10.1145/3712285.3759785), [IBM SQD workflow paper](https://research.ibm.com/publications/practical-example-of-optimal-scheduling-of-hybrid-quantum-classical-workflows), [Pollux paper](https://www.usenix.org/conference/osdi21/presentation/qiao).

## Qonductor

Qonductor addresses cloud orchestration of hybrid quantum-classical applications, balancing QoS and resource efficiency across heterogeneous and contended QPUs. This experiment has one isolated workload, no QPU fleet, and no competing jobs. The defensible adaptation is a local resource estimator: it compares modeled quantum stage cost with measured worker wall time and chooses bounded sample exposure versus nested expansion, with CPU choice from the validated profile. It cannot evaluate QPU load balancing, cloud queueing, fidelity-aware device selection, or multi-tenant QoS.

## IBM SQD workflow scheduling

The IBM example coordinates dependent quantum and HPC stages through workflow scheduling and an HPC workload manager. The adaptation preserves the quantum-stage → classical-stage dependency and bounded stage slices for one SQD workflow. It cannot evaluate LSF queue topology, data movement, locality, or competition among workflows. It is not a reproduction of IBM scheduling.

## Pollux

Pollux co-adapts per-job resources and training parameters to maximize goodput while enforcing cluster fairness. SQD has no training loss, learning-rate schedule, or competing-job fairness problem. The adaptation uses observed discovery and converged energy improvement as a local useful-progress signal and scores sample/batch/CPU choices by progress per modeled resource cost. It does not claim Pollux's goodput or cluster scheduler behavior.
