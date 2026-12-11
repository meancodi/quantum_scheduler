# Limitations and unresolved issues

- No quantum hardware execution or noise/recovery study; molecular UCJ samples are generated classically.
- H14 reference is approximate CCSD(T); exact chemical accuracy is not established there. H12 misses 1.6 mHa with this sample pool.
- The first sweep has unknown eigensolver convergence flags. Later tasks capture the flag; residual norms remain unmeasured.
- The scheduler uses measured-trace replay with isolated solve costs. Real contention was measured separately, not incorporated into a calibrated overlap model.
- Molecular preparation, sampling postprocessing, worker launch and hardware queue variability are excluded from replay makespan. Actual preparation/sampling times are retained separately.
- Five seeds estimate sample variability, not broad chemistry generalization. H8-only cost/progress models extrapolate poorly.
- Named literature policies are documented heuristic proxies, not faithful replications. A strong tuned FIFO baseline is included; beating original systems remains untested.
- Runtime stops on explicit action/budget limits; there is no justified probabilistic scientific convergence detector.
- Conservative memory reservations prevent modeled oversubscription, but RAM pressure is modest and not forced artificially. RSS sums may double-count shared pages.
- Sequential catalog acquisition can be affected by OS noise and overlapping preparation/scaling campaigns. No CPU pinning or P/E-core isolation was performed.
- This is a bounded five-seed campaign, not an exhaustive survey of every molecule, active space, basis or quantum ansatz in the request.

Final audit: all 263 canonical isolated solve configurations have explicit successful convergence flags. Historical null-flag runs remain in raw storage, but are superseded in analysis. The million-shot follow-up addresses H12 sampling accuracy; its earlier 100k-shot chemical-accuracy failure is not hidden.
