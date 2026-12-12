# Multi-job DDS scheduling

This versioned experiment evaluates six inter-job scheduling policies over compatible standalone DDS traces:

`fixed_fifo`, `stage_balanced`, `cpu_adaptive`, `dds_fifo`, `dds_fair` and `dds_cmp`.

Primary scope is HF/STO-3G, stretched N2/STO-3G, C2H2/STO-3G and H12/STO-3G with seeds 7 and 11. It contains 36 simultaneous-arrival experiments and 12 separate staggered-arrival replays. The discrete-event scheduler models one quantum resource and admits measured isolated classical actions under eight processors and 8 GiB aggregate memory.

Run the replay with:

```text
python -m experiments.multi_job_dds.source_code.run_experiment
```

Run the actual two-worker validation with:

```text
python -m experiments.multi_job_dds.source_code.run_concurrent_validation
```

Results are under `results/multi_job_dds_v1/`. Numerical traces are reused only when the workload, seed, explicit source trace, worker identity and resource metadata match. The scheduler does not modify DDS decision logic or use reference energies for runtime decisions.
