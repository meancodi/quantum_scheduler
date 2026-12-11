# Experimental methodology

Development: two H2 basis sets. Tuning: H8/STO-3G at 1 Angstrom spacing. Held out: H6/6-31G and stretched H10/STO-3G at 1.2 Angstrom. Larger untrained workloads: H12 and H14 at 1 Angstrom. Seeds: 7,11,19,23,31. Seed-specific sample pools are identical across policy replays. Each measured configuration is solved in a fresh process.

The main study contains 510 replay experiments and 1020 molecular executions: 17 policies/ablations x 5 seeds x 3 modeled shot costs x 2 arrival patterns. The large-mixture extension repeats these scenarios with four jobs. These are trace replays, not thousands of new numerical solves. Measured concurrency is a separate physical experiment and is not secretly folded into trace timing.

Reference files are evaluation-only. Thresholds are 1.6,5,10,25,50 mHa; missing targets are censored. Equal-time-budget observations use 0.1,1,5,10 modeled seconds and explicitly mark jobs with no completed observation. One quantum resource, 4 modeled CPUs, 8 GiB, 1 GiB per solve, 20 ms submission overhead. Shot costs: 1,10,100 microseconds. Arrivals simultaneous or 0.5 seconds apart. Processor budget is a dispatch check using predictions; a running action may overrun it. No hard preemptive CPU-budget claim is made.

Reported Student-t 95% intervals and paired strategy differences use five seeds. Per-job descriptive summaries pool two molecules; they are not independent molecular population estimates. Strategy replay order does not affect measurements because the same immutable traces are reused. Confidence intervals do not capture model or approximate-reference bias.
