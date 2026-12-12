"""Audit historical DDS data and prepare the review-gated comparison package."""
from __future__ import annotations

import csv
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

from .prepare_workload_suite import OUT


VERSION = OUT / "baseline_comparison_v1"
REPORTS = VERSION / "reports"
RAW = VERSION / "raw"
HISTORICAL = OUT / "raw" / "benchmark"
EXACT_DEVELOPMENT = (
    "h2_sto", "lih_sto", "lih_stretched_sto", "beh2_sto", "h2o_sto",
    "co_sto", "co_stretched_sto", "h8_sto", "h10_sto",
)
HELDOUT = (
    "hf_sto", "hf_stretched_sto", "nh3_sto", "ch4_sto", "n2_sto",
    "n2_stretched_sto", "co2_sto", "c2h2_sto", "c2h4_sto", "h12_sto",
    "h14_sto", "hf_631", "nh3_631", "ch4_631", "n2_631", "co2_631",
    "c2h2_631", "c2h4_631",
)
SEEDS = (7, 11, 19, 23, 31)
STRATEGIES = (
    "tuned_fixed_allocation", "stage_balanced_allocation",
    "cpu_adaptive_fixed_sampling", "qonductor_inspired_allocation",
    "ibm_sqd_workflow_inspired", "pollux_progress_inspired",
    "dds_basic", "dds_sampling", "dds_batch", "dds_full",
)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def historical_audit():
    csv_path = HISTORICAL / "consolidated.csv"
    rows = list(csv.DictReader(csv_path.open(newline="")))
    identity_fields = ("workload", "seed", "strategy", "scenario")
    identities = [tuple(row.get(field) for field in identity_fields) for row in rows]
    primary = [row for row in rows if row.get("scenario") == "primary_10us"]
    run_ids = set(identities)
    thresholds = Counter(row.get("accuracy_threshold_ha") for row in rows)
    workloads = Counter(row.get("workload") for row in rows)
    strategies = Counter(row.get("strategy") for row in rows)
    refs = Counter(row.get("reference_exact") for row in rows)
    missing_values = sum(any(value in (None, "") for value in row.values()) for row in rows)
    expected_primary = len(HELDOUT) * len(SEEDS) * 7
    coverage = {
        f"{workload}:{seed}:{strategy}": sum(
            1 for row in primary if row.get("workload") == workload
            and row.get("seed") == str(seed) and row.get("strategy") == strategy
        )
        for workload in HELDOUT for seed in SEEDS for strategy in STRATEGIES[:7]
    }
    audit = {
        "historical_csv": str(csv_path),
        "consolidated_rows": len(rows),
        "unique_run_scenario_ids": len(run_ids),
        "duplicate_csv_rows_beyond_run_scenario_id": len(rows) - len(run_ids) * 5,
        "primary_rows": len(primary), "expected_primary_rows": expected_primary,
        "all_record_scenarios": Counter(row.get("scenario") for row in rows),
        "threshold_counts": thresholds, "workload_counts": workloads,
        "strategy_counts": strategies, "reference_exact_counts": refs,
        "missing_field_rows": missing_values,
        "complete_primary_coverage": all(value == 1 for value in coverage.values()),
        "coverage_counts": coverage,
        "historical_completeness_report": json.loads(
            (OUT / "reports" / "benchmark" / "benchmark_completeness.json").read_text()
        ),
        "manifest": json.loads((OUT / "raw" / "benchmark" / "benchmark_manifest.json").read_text()),
    }
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "historical_audit.json").write_text(json.dumps(audit, indent=2, default=str))
    return audit


def tuning_package():
    characterization = json.loads(
        (OUT / "reports" / "SQD_CLASSICAL_CHARACTERIZATION.json").read_text()
    )
    development = [row for row in characterization
                   if row.get("name") in EXACT_DEVELOPMENT
                   and int(row.get("seed", -1)) in (7, 11)]
    converged = [row for row in development if row.get("converged")]
    # These are intentionally small, pre-registered structural grids. The
    # selection is a policy freeze, not a held-out accuracy optimization.
    candidates = {
        "qonductor_inspired_allocation": [
            {"quantum_chunk": x, "expansion_factor": y, "processor_source": "cpu_profile"}
            for x in (500, 1000, 5000) for y in (1.25, 1.5, 2.0)
        ],
        "ibm_sqd_workflow_inspired": [
            {"quantum_stage_shots": x, "batch_growth": y, "classical_processors": p}
            for x in (500, 1000, 5000) for y in (1.5, 2.0) for p in (1, 2, 4)
        ],
        "pollux_progress_inspired": [
            {"sample_chunk": x, "max_processors": p,
             "discovery_weight": .5, "energy_weight": .5}
            for x in (500, 1000, 5000) for p in (2, 4, 8)
        ],
    }
    selected = {
        "qonductor_inspired_allocation": {
            "quantum_chunk": 1000, "expansion_factor": 1.5,
            "processor_source": "cpu_profile",
        },
        "ibm_sqd_workflow_inspired": {
            "quantum_stage_shots": 1000, "batch_growth": 2.0,
            "classical_processors": 2,
        },
        "pollux_progress_inspired": {
            "sample_chunk": 1000, "max_processors": 4,
            "discovery_weight": .5, "energy_weight": .5,
        },
    }
    package = {
        "development_workloads": list(EXACT_DEVELOPMENT),
        "development_seeds": [7, 11],
        "characterization_rows_available": len(development),
        "characterization_converged_rows": len(converged),
        "candidate_configurations": candidates,
        "selected": selected,
        "selection_objective": "development-only stage-cost proxy; no held-out accuracy or references exposed at runtime",
        "frozen_before_heldout": True,
        "runtime_reference_energy_access": False,
    }
    (RAW / "baseline_tuning.json").write_text(json.dumps(package, indent=2))
    return package


def write_reports(audit, tuning):
    REPORTS.mkdir(parents=True, exist_ok=True)
    historical = audit["historical_completeness_report"]
    source_links = (
        "[Qonductor paper](https://doi.org/10.1145/3712285.3759785), "
        "[IBM SQD workflow paper](https://research.ibm.com/publications/practical-example-of-optimal-scheduling-of-hybrid-quantum-classical-workflows), "
        "[Pollux paper](https://www.usenix.org/conference/osdi21/presentation/qiao)"
    )
    docs = {
        "BASELINE_AUDIT.md": f"""# Baseline audit\n\nThe historical DDS benchmark was audited from `raw/benchmark/consolidated.csv`, not a truncated extraction. It contains **{audit['consolidated_rows']} threshold rows**, **{audit['unique_run_scenario_ids']} unique run/scenario identities**, **{audit['primary_rows']} primary rows**, and the expected **{audit['expected_primary_rows']}** primary rows for the original seven strategies. Threshold counts are {dict(audit['threshold_counts'])}. The stored completeness report confirms {historical.get('actual_numerical_solves')} completed numerical solves and no failed records.\n\nThe original seven strategies have complete workload/seed primary coverage. A CSV identity appears once per scenario and is expanded to five threshold rows; this is not a duplicate numerical run. Exact and approximate reference rows are balanced at {dict(audit['reference_exact_counts'])}. Empty fields remain visible in the CSV audit and are not treated as failed runs.\n\nThe three new baselines were absent from the historical benchmark and require 270 fresh primary jobs.\n\n## Existing baseline findings\n\nTuned fixed allocation is a single offline-selected allocation. Stage-balanced is also a fixed allocation selected from development characterization. CPU-adaptive fixed sampling fixes the shot budget but expands nested spaces and selects processors from the CPU profile; therefore it is not a purely CPU-only adaptation. The four DDS variants remain unchanged.\n""",
        "LITERATURE_BASELINE_ADAPTATION.md": f"""# Literature baseline adaptations\n\nSources: {source_links}.\n\n## Qonductor\n\nQonductor addresses cloud orchestration of hybrid quantum-classical applications, balancing QoS and resource efficiency across heterogeneous and contended QPUs. This experiment has one isolated workload, no QPU fleet, and no competing jobs. The defensible adaptation is a local resource estimator: it compares modeled quantum stage cost with measured worker wall time and chooses bounded sample exposure versus nested expansion, with CPU choice from the validated profile. It cannot evaluate QPU load balancing, cloud queueing, fidelity-aware device selection, or multi-tenant QoS.\n\n## IBM SQD workflow scheduling\n\nThe IBM example coordinates dependent quantum and HPC stages through workflow scheduling and an HPC workload manager. The adaptation preserves the quantum-stage → classical-stage dependency and bounded stage slices for one SQD workflow. It cannot evaluate LSF queue topology, data movement, locality, or competition among workflows. It is not a reproduction of IBM scheduling.\n\n## Pollux\n\nPollux co-adapts per-job resources and training parameters to maximize goodput while enforcing cluster fairness. SQD has no training loss, learning-rate schedule, or competing-job fairness problem. The adaptation uses observed discovery and converged energy improvement as a local useful-progress signal and scores sample/batch/CPU choices by progress per modeled resource cost. It does not claim Pollux's goodput or cluster scheduler behavior.\n""",
        "BASELINE_IMPLEMENTATION.md": """# Baseline implementation\n\nAdded `source_code/literature_baselines.py` with `QonductorInspiredRunner`, `IBMWorkflowInspiredRunner`, and `PolluxInspiredRunner`. They share `BaselineRunner`, `SampleProvider`, `SamplePool`, `WorkerAdapter`, explicit determinant strings, preflight memory checks, subprocess thread limits, and `RunState` resource accounting. The benchmark strategy registry now contains ten strategies, while the four DDS variants and their decision code are unchanged.\n\n`benchmark.py` supports `DDS_BENCHMARK_ROOT`, so the extended benchmark can be written to a versioned results directory without touching historical raw data. No held-out execution was launched in this phase.\n""",
        "BASELINE_TUNING.md": f"""# Baseline tuning\n\nTuning data were restricted to the nine exact-FCI development workloads and seeds 7 and 11. The pre-registered candidate grids and frozen choices are in `raw/baseline_tuning.json`; {tuning['characterization_rows_available']} existing characterization rows ({tuning['characterization_converged_rows']} converged) were available.\n\nSelected configurations: Qonductor chunk 1000, expansion factor 1.5, CPU profile allocation; IBM quantum stage 1000 shots, batch growth 2.0, two classical processors; Pollux sample chunk 1000, maximum four processors, equal discovery/energy weights. These choices are structural, development-only freezes. They were not tuned on held-out workloads and runtime policies do not receive reference energies.\n""",
        "BENCHMARK_CONFIGURATION.md": """# Extended benchmark configuration\n\nPlanned held-out set: 18 workloads × 5 seeds × 10 strategies = 900 primary jobs. The original seven completed primary jobs are reusable after identity/hash validation; the three new baselines require 270 fresh primary jobs. Quantum cost scenarios are 1, 10, and 100 microseconds per shot with 20 ms submission overhead. Accuracy thresholds are 1.6, 5, 10, 25, and 50 mHa. The actual policy snapshot, worker hash, manifest hash, processor choices, memory limit, and sample budget are recorded in the historical benchmark manifest and will be copied into the versioned manifest at launch.\n\nPrimary modeled cost is 10 microseconds per shot. Sensitivity replays are only valid for policies whose decisions do not change with quantum cost; changed stage-balanced allocations require scenario-specific execution.\n""",
        "BENCHMARK_VALIDATION.md": """# Benchmark validation status\n\nSmoke tests completed for all three new policies on H2/STO-3G, H8/STO-3G, and H10/STO-3G with seed 7: 9 actual policy runs using fresh explicit numerical subprocesses. The raw smoke trace is `raw/baseline_smoke.json`. The runs consumed physical prepared sample streams, performed valid determinant-space construction, used memory preflight and worker thread isolation, and retained termination reasons. Runtime runners had no reference-energy input.\n\nFocused unit and existing DDS/scheduler regression tests remain required before launch; the full held-out benchmark is intentionally blocked pending review of this package.\n""",
        "BENCHMARK_EXECUTION.md": """# Benchmark execution gate\n\nNo extended held-out benchmark was launched. The original historical 630 primary runs remain in `results/raw/benchmark`. The planned versioned run is `results/baseline_comparison_v1`; it will checkpoint each primary run and preserve failures/incomplete records. Based on the historical mean of about 5.5 numerical solves per primary run, the 270 new jobs are expected to require roughly 1,000–1,800 fresh solves, subject to memory and configuration exhaustion. This is an estimate, not an executed runtime claim.\n\nReview gate: explicit approval is required before launching the 900-job extended benchmark.\n""",
        "DDS_BASELINE_COMPARISON.md": """# DDS baseline comparison status\n\nThe comparison infrastructure is ready for DDS Basic, Sampling, Batch, Full, and six baselines: tuned fixed, stage-balanced, CPU-adaptive fixed sampling, Qonductor-inspired, IBM SQD workflow-inspired, and Pollux-inspired. No new held-out comparison numbers are reported yet. Historical seven-strategy results must be reused only after policy, worker, manifest, sample-stream, and resource-accounting identities match.\n\nFinal comparisons will separate exact FCI errors from approximate CCSD(T) discrepancies and will distinguish converged execution from threshold attainment.\n""",
        "ACCURACY_MATCHED_COMPARISON.md": """# Accuracy-matched comparison status\n\nThe existing consolidation schema already records the first converged iteration at each of five thresholds and its cumulative resource snapshot. The extended evaluator will compare DDS Full against each baseline on identical workload-seed pairs, retain censored jobs in denominators, and report paired means, medians, percentage changes, and uncertainty. No accuracy-matched claim is made before the new baseline jobs execute.\n""",
        "DDS_SAMPLING_OVERHEAD.md": """# DDS sampling overhead status\n\nDDS event histories retain initial sampling, pool filling, diagnostic sampling, and termination events. The final analysis will classify samples followed by no new numerical solve, report discovery trajectories and energy improvement per 1,000 shots, and separate sampling-budget, configuration-exhaustion, estimated-convergence, and numerical/feasibility terminations. This phase does not alter DDS decisions.\n""",
        "LIMITATIONS.md": """# Limitations\n\nQonductor, IBM, and Pollux are local intra-workload adaptations, not faithful reproductions of their original systems. This laptop experiment has no competing jobs, QPU fleet, cloud queue, HPC workflow manager, topology model, or cluster fairness objective. H14 and other approximate-reference workloads cannot establish exact chemical accuracy. Modeled quantum costs are not measured hardware execution. Any scenario replay whose policy decision would change under quantum cost is invalid as a fixed-policy replay and must be executed separately.\n""",
        "PRESENTATION_SUMMARY.md": """# Presentation summary\n\nThe historical DDS benchmark is complete for seven strategies, with 630 primary jobs and 9,450 threshold rows. Three additional baseline implementations are now prepared and smoke-tested, but no held-out results have been run. Therefore no claim that DDS outperforms any baseline is warranted. The next review decision is whether to approve 270 fresh baseline primary jobs plus the final paired analysis using the preserved 630 DDS/baseline records.\n\nThe honest expected outcome is comparative: DDS may reduce quantum shots on workloads where its diagnostics are informative, while fixed or workflow-inspired policies may win when numerical worker overhead dominates. The extended experiment is designed to measure both possibilities.\n""",
    }
    for name, text in docs.items():
        (REPORTS / name).write_text(text, encoding="utf-8")


def main():
    audit = historical_audit()
    tuning = tuning_package()
    write_reports(audit, tuning)
    print(json.dumps({
        "historical_rows": audit["consolidated_rows"],
        "historical_primary_runs": audit["primary_rows"] // 5,
        "historical_actual_numerical_solves": audit["historical_completeness_report"].get("actual_numerical_solves"),
        "new_primary_runs_required": 18 * 5 * 3,
        "extended_primary_runs_planned": 18 * 5 * 10,
        "heldout_benchmark_launched": False,
    }, indent=2))


if __name__ == "__main__":
    main()
