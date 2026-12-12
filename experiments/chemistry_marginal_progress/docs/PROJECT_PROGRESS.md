# Project progress

All eleven phases were exercised in the existing chemistry_marginal_progress experiment. This is a bounded completed campaign, with explicit research limitations rather than a claim that every aspirational feature is solved.

- 438 raw numerical tasks retained; 263 canonical isolated solve configurations. Earlier measurements were retained and convergence-audited.
- Nine completed preparation cases (seven base workloads plus two million-shot follow-ups); H16 preflight failed safely.
- Five seeds, seven policies, ten ablations, three quantum cost scenarios and two arrival patterns. 1,020 main replay experiments represent 3,060 molecular job executions across the two studies; tuning and sensitivity replay records are separate.
- H12 million-shot follow-up reaches 0.71-0.79 mHa exact FCI error; H14 is within 1.6 mHa of approximate CCSD(T), not certified exact chemical accuracy.
- Four-job proposed replay saves about 21.1% makespan against tuned FIFO, costs more CPU-seconds, and uses equal shots. Live-scheduler benefit remains unproven.
- Existing six regression tests and sixteen validated tests pass; an actual isolated H2 smoke solve also passed.

Pending research: live contention-aware policy evaluation, stronger molecular cost features, exact/high-confidence H14 references, noisy configuration recovery, residual monitoring, confidence-based scientific stopping, faithful external-system reproductions and broader molecule families. No work is blocked on user approval.

See ../results/validated_v2/reports/INDEX.md for all reports and figures.
# Current DDS implementation update

The reference-free DDS state/controller was added under
`source_code/dds.py`, with focused tests in `source_code/tests/test_dds.py`.
It preserves ordered molecular sample prefixes, cumulative frequencies and
resource/indicator history, and enforces the configured 8 GiB, one-million
shot and 30-iteration bounds. The validated numerical worker and prior
`results/validated_v2/` artifacts are unchanged. This controller implementation
has not yet been used to claim a new held-out benchmark result; such results
must be generated from measured worker executions and retained as a new
versioned result set.
