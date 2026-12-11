# Baseline methodology

Fixed FIFO is selected from the H8 measured grid: minimum observed resource cost within 1.6 mHa of the best *observed tuning* energy; no reference oracle is used. It selects 100k shots, batch 2000, one processor. CPU-adaptive fixes sampling at 100k while choosing subspace/thread actions. Stage-balanced minimizes predicted quantum/classical duration mismatch.

[Qonductor](https://franciscoromao.github.io/files/Qonductor_sc25.pdf) trades quantum fidelity against completion time using resource plans, NSGA-II and multicriteria selection over heterogeneous QPUs. Our qonductor_proxy uses progress minus weighted cost; it does not reproduce NSGA-II, fidelity, QPU heterogeneity, Kubernetes or its Pareto selector.

[Pollux](https://www.usenix.org/conference/osdi21/presentation/qiao) co-adapts distributed training resources and batch size using goodput: system throughput and statistical efficiency. pollux_proxy uses predicted energy progress per allocated CPU-second, adapting batch and processors. It does not reproduce gradient noise, elastic GPU placement or the Pollux optimizer. It is a local comparison heuristic, not a strong reproduction of Pollux.

[IBM workflow scheduling](https://research.ibm.com/publications/practical-example-of-optimal-scheduling-of-hybrid-quantum-classical-workflows) considers workflow dependencies and resource topology in an HPC manager. The accessible abstract does not specify an implementable full policy. ibm_proxy is shortest predicted stage cost under dependencies, without topology, locality or HPC integration; no claim of optimal IBM reproduction is made.

All policies use identical measured catalogs, sample seeds, CPU/memory pools and configurable safety limits. Each receives 3 cost-weight pilots across 5 tuning seeds, though this parameter is inactive in some policies. FIFO terminates after its single tuned fixed allocation; adaptive policies exhaust their monotone feasible grid or budgets. This difference is explicit and the accuracy-matched evaluation prevents treating extra iterations as inherently better. The experiment cannot establish superiority over the original external systems.
