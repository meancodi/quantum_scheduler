# Design decisions

- Preserve legacy data and entry points; place the corrected pipeline in
  `source_code/validated` and immutable numerical tasks in `results/validated_v2/raw`.
- Replace the generic circuit only in the corrected numerical path with a CCSD-derived
  UCJ state. Reuse the official addon fixed-space solver rather than implement another.
- Use full molecular spaces and fixed-particle-number simulation; nuclear repulsion is
  added once. No unreported frozen-core or active-space approximation is introduced.
- Separate reference artifacts from runtime arrays and schedule only on observed data.
- Use causal trace replay for broad policy comparisons and actual subprocess execution
  for characterization/concurrency. Do not equate the two kinds of evidence.
- Use a conservative memory guard and fixed-sector estimate. H16 failure is retained.
- Do not declare scientific convergence without confidence evidence. Grid/budget stopping
  is explicit and may leave accuracy targets unmet.
- Literature-inspired heuristics are proxies with documented missing assumptions.
- Raw early runs with unknown solver convergence are retained; explicit convergence
  audits supersede them in canonical analysis. Concurrent rows never replace isolated
  timing rows in the replay catalog.
