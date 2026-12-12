# Benchmark execution gate

No extended held-out benchmark was launched. The original historical 630 primary runs remain in `results/raw/benchmark`. The planned versioned run is `results/baseline_comparison_v1`; it will checkpoint each primary run and preserve failures/incomplete records. Based on the historical mean of about 5.5 numerical solves per primary run, the 270 new jobs are expected to require roughly 1,000–1,800 fresh solves, subject to memory and configuration exhaustion. This is an estimate, not an executed runtime claim.

The historical per-iteration worker-wall mean was 2.436 s, giving a rough serial worker-time estimate of 0.68-1.22 hours for the estimated 1,000-1,800 new solves, before controller, sampling, retries, and failures. This is an estimate, not an executed runtime claim.

Review gate: explicit approval is required before launching the 900-job extended benchmark.
