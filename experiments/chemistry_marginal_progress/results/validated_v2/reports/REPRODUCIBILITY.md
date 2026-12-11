# Reproducibility

From repository root, use venv/Scripts/python.exe -m experiments.chemistry_marginal_progress.source_code.validated.run_all. Add --resume-analysis to regenerate models, replays and reports from existing measurements without launching chemistry.

requirements-lock.txt and environment.json record the actual environment; hardware.json records RAM and cores. Every raw/<hash>/task.json stores geometry or sample-pool path, parameters and seed; worker.log, measurement.json, memory.json and status.json retain outputs and failures. manifest.jsonl is append-only. Checkpoints hold runtime.npz, five sample pools and separate evaluation.json. Moving the repository requires regenerating task paths; hashed task IDs currently include absolute paths.

The run entry tests first, prepares missing workloads, profiles, tests real concurrency, fits on H8 only, tunes, evaluates held-out and large mixtures, generates reports and reruns validation. Cached failures remain visible; retry intentionally by execute(..., resume=False). Do not mix legacy comparison.json conclusions with validated_v2.
