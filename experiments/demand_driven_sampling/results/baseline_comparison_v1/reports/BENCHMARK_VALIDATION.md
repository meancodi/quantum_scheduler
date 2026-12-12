# Benchmark validation status

Smoke tests completed for all three new policies on H2/STO-3G, H8/STO-3G, and H10/STO-3G with seed 7: 9 actual policy runs using fresh explicit numerical subprocesses. The raw smoke trace is `raw/baseline_smoke.json`. The runs consumed physical prepared sample streams, performed valid determinant-space construction, used memory preflight and worker thread isolation, and retained termination reasons. Runtime runners had no reference-energy input.

Focused unit and existing DDS/scheduler regression tests remain required before launch; the full held-out benchmark is intentionally blocked pending review of this package.
