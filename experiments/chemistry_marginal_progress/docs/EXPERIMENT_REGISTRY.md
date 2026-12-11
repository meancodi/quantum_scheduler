# Experiment registry

| Phase | Objective/configuration | Artifact location under results/validated_v2 |
|---|---|---|
| 1 | H2 STO-3G and 6-31G correctness, 100k samples | raw; reports/SQD_VALIDATION.md |
| 2 | Seven prepared workloads through H14; H16 preflight boundary | checkpoints; hardware.json; candidate_survey.json |
| 3 | Shots, batch, threads, joint scaling, five seeds; real concurrency | raw; concurrency.json; processed/characterization.csv |
| 4 | Discovery, saturation, energy, dimensions, scaling analysis | plots; reports/WORKLOAD_CHARACTERIZATION.md |
| 5 | H8-only cost/progress fit, held-out predictions | models.json; processed/predictions.json |
| 6 | Causal global scheduling with independent resource pools | source_code/validated/events.py; test_events.py |
| 7 | Seven documented policies, common executor, fixed-baseline tuning | reports/BASELINE_METHODOLOGY.md |
| 8 | Three cost weights x five tuning seeds per policy | processed/tuning.json |
| 9 | Five paired seeds, three quantum costs, two arrival patterns | processed/replays.json; processed/large_mixture |
| 10 | Accuracy thresholds, equal time budget, Pareto, ten ablations | processed/accuracy.json; equal_budget.json; pareto.json |
| 11 | Human-readable reports, PNG/PDF figures, limitations | reports/INDEX.md; plots |

The 18 molecule/basis candidate survey is a memory-feasibility survey, not 18 completed
chemistry experiments. Large-mixture H14 reference discrepancies remain approximate.
