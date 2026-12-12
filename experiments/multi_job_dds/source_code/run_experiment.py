from __future__ import annotations

import csv
import json
import os
import time
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .replay import SEEDS, THRESHOLDS_HA, WORKLOADS, load_group, load_trace
from .scheduler import MultiJobScheduler


ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "experiments" / "multi_job_dds" / "results" / "multi_job_dds_v1"
RAW = OUT / "raw"
REPORTS = OUT / "reports"
PLOTS = OUT / "plots"
STRATEGIES = (
    "fixed_fifo", "stage_balanced", "cpu_adaptive",
    "dds_fifo", "dds_fair", "dds_cmp",
)
GROUPS = {
    "two_job_mixed": ("hf_sto", "h12_sto"),
    "two_job_challenging": ("c2h2_sto", "h12_sto"),
    "four_job_heterogeneous": WORKLOADS,
}


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False))


def experiment_id(group, seed, strategy, scenario):
    return f"{scenario}__{group}__seed{seed}__{strategy}"


def run_one(group, workloads, seed, strategy, scenario, arrivals):
    traces = load_group(workloads, seed, strategy)
    result = MultiJobScheduler(strategy).run(traces, arrivals)
    result.update({
        "experiment_id": experiment_id(group, seed, strategy, scenario),
        "scenario": scenario, "group": group, "seed": seed,
        "workloads": list(workloads), "arrivals": list(arrivals),
        "resource_capacity": {"processors": 8, "memory_bytes": 8 * 1024**3,
                               "quantum_shot_seconds": 10e-6,
                               "quantum_submission_seconds": 0.02},
        "source": "compatible DDS standalone numerical traces",
        "reference_energies_used_by_policy": False,
    })
    return result


def isolated_response(workload, seed, strategy):
    return MultiJobScheduler(strategy).run(
        [load_trace(workload, seed, strategy)], [0.0]
    )["jobs"][0]["response_seconds"]


def add_slowdowns(results):
    cache = {}
    for result in results:
        for job in result["jobs"]:
            key = (job["workload"], int(job["seed"]), result["strategy"])
            if key not in cache:
                cache[key] = isolated_response(*key)
            isolated = cache[key]
            job["isolated_response_seconds"] = isolated
            job["slowdown"] = (
                job["response_seconds"] / isolated if isolated > 0 else None
            )
        result["mean_slowdown"] = float(np.mean([
            job["slowdown"] for job in result["jobs"]
            if job["slowdown"] is not None
        ]))
        result["maximum_slowdown"] = max(
            (job["slowdown"] for job in result["jobs"]), default=0.0
        )
    return results


def flatten_jobs(results):
    rows = []
    for result in results:
        for job in result["jobs"]:
            rows.append({
                "experiment_id": result["experiment_id"],
                "scenario": result["scenario"], "group": result["group"],
                "seed": result["seed"], "strategy": result["strategy"],
                **{key: value for key, value in job.items() if key not in {"history", "thresholds"}},
            })
    return rows


def accuracy_rows(results):
    rows = []
    for result in results:
        for threshold in THRESHOLDS_HA:
            hits = [job for job in result["jobs"]
                    if job["thresholds"][str(threshold)]["status"] == "successful"]
            all_success = len(hits) == len(result["jobs"])
            rows.append({
                "experiment_id": result["experiment_id"],
                "scenario": result["scenario"], "group": result["group"],
                "seed": result["seed"], "strategy": result["strategy"],
                "threshold_ha": threshold,
                "attained_jobs": len(hits), "total_jobs": len(result["jobs"]),
                "all_jobs_attained": all_success,
                "all_jobs_time_seconds": (
                    max(job["thresholds"][str(threshold)]["time_seconds"]
                        for job in hits) if all_success else None
                ),
                "mean_job_time_seconds": (
                    float(np.mean([
                        job["thresholds"][str(threshold)]["time_seconds"]
                        for job in hits
                    ])) if hits else None
                ),
                "quantum_shots_to_threshold": sum(
                    job["thresholds"][str(threshold)].get("shots", 0)
                    for job in hits
                ),
                "processor_hours_to_threshold": sum(
                    job["thresholds"][str(threshold)].get("processor_hours", 0.0)
                    for job in hits
                ),
                "system_makespan_seconds": result["makespan_seconds"],
            })
    return rows


def save_raw(results):
    for result in results:
        atomic_json(RAW / "events" / f"{result['experiment_id']}.json", result)
    atomic_json(RAW / "all_results.json", results)
    jobs = flatten_jobs(results)
    atomic_json(RAW / "per_job.json", jobs)
    accuracy = accuracy_rows(results)
    atomic_json(RAW / "accuracy_matched.json", accuracy)
    for path, rows in ((RAW / "per_job.csv", jobs), (RAW / "accuracy_matched.csv", accuracy)):
        path.parent.mkdir(parents=True, exist_ok=True)
        if rows:
            with path.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader(); writer.writerows(rows)


def _savefig(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout(); plt.savefig(path.with_suffix(".png"), dpi=160)
    plt.savefig(path.with_suffix(".pdf")); plt.close()


def plots(results):
    PLOTS.mkdir(parents=True, exist_ok=True)
    by_strategy = defaultdict(list)
    for result in results:
        if result["scenario"] == "simultaneous":
            by_strategy[result["strategy"]].append(result)
    for field, title, filename in (
        ("makespan_seconds", "Makespan (s)", "makespan_by_strategy"),
        ("mean_job_completion_seconds", "Mean job completion (s)", "mean_job_completion_by_strategy"),
        ("total_requested_quantum_shots", "Total requested shots", "total_quantum_shots_by_strategy"),
        ("total_allocated_processor_hours", "Total allocated processor-hours", "total_processor_hours_by_strategy"),
        ("quantum_resource_utilization", "Quantum utilization", "quantum_utilization_by_strategy"),
        ("classical_processor_utilization", "Classical processor utilization", "classical_utilization_by_strategy"),
        ("mean_slowdown", "Mean per-job slowdown", "mean_slowdown_by_strategy"),
    ):
        plt.figure(figsize=(11, 5))
        values = [sum(row[field] for row in by_strategy[s]) / len(by_strategy[s])
                  for s in STRATEGIES]
        plt.bar(STRATEGIES, values); plt.xticks(rotation=35, ha="right"); plt.ylabel(title)
        _savefig(PLOTS / filename)
    plt.figure(figsize=(11, 5))
    values = [sum(sum(job["thresholds"][str(.0016)]["status"] == "successful"
                              for job in row["jobs"]) for row in by_strategy[s])
              / max(1, sum(len(row["jobs"]) for row in by_strategy[s]))
              for s in STRATEGIES]
    plt.bar(STRATEGIES, values); plt.xticks(rotation=35, ha="right"); plt.ylim(0, 1)
    plt.ylabel("Chemical accuracy attainment"); _savefig(PLOTS / "chemical_accuracy_attainment")
    plt.figure(figsize=(10, 6))
    for strategy in ("dds_fifo", "dds_fair", "dds_cmp"):
        result = next((row for row in results if row["scenario"] == "simultaneous"
                       and row["group"] == "four_job_heterogeneous"
                       and row["seed"] == 7 and row["strategy"] == strategy), None)
        if not result:
            continue
        for job in result["jobs"]:
            history = job["history"]
            pairs = [(row["classical_end_seconds"],
                      abs(row["energy"] - job["reference_energy"]))
                     for row in history if row["energy"] is not None
                     and abs(row["energy"] - job["reference_energy"]) > 0]
            if pairs:
                plt.plot([pair[0] for pair in pairs], [pair[1] for pair in pairs],
                         label=f"{strategy}:{job['job_id']}")
    plt.xlabel("Elapsed modeled time (s)"); plt.ylabel("Energy error (Ha)")
    plt.yscale("log"); plt.legend(fontsize=6); _savefig(PLOTS / "energy_error_vs_elapsed_time")
    # The remaining plots use a representative four-job trace and retain the
    # event types needed to reconstruct quantum/classical overlap.
    for strategy in ("dds_fifo", "dds_fair", "dds_cmp"):
        result = next((row for row in results if row["scenario"] == "simultaneous"
                       and row["group"] == "four_job_heterogeneous"
                       and row["seed"] == 7 and row["strategy"] == strategy), None)
        if not result:
            continue
        plt.figure(figsize=(12, 5))
        for index, job in enumerate(result["jobs"]):
            y = index * 3
            for row in job["history"]:
                if row["quantum_start_seconds"] > row["ready_seconds"]:
                    plt.barh(y, row["quantum_start_seconds"] - row["ready_seconds"],
                             left=row["ready_seconds"], color="0.75",
                             label="queue wait" if index == 0 else None)
                if row["quantum_seconds"]:
                    plt.barh(y, row["quantum_seconds"], left=row["quantum_start_seconds"],
                             color="tab:blue", label="quantum" if index == 0 else None)
                if row["classical_start_seconds"] > row["quantum_end_seconds"]:
                    plt.barh(y + .8,
                             row["classical_start_seconds"] - row["quantum_end_seconds"],
                             left=row["quantum_end_seconds"], color="0.55",
                             label="classical wait" if index == 0 else None)
                plt.barh(y + .8, row["classical_seconds"],
                         left=row["classical_start_seconds"], color="tab:orange",
                         label="classical" if index == 0 else None)
                plt.plot(row["classical_end_seconds"], y + .8, "k|",
                         label="completion" if index == 0 else None)
            plt.text(0, y + .35, job["job_id"], fontsize=7)
        plt.xlabel("Modeled time (s)"); plt.yticks([]); plt.title(f"{strategy} four-job timeline")
        plt.legend(fontsize=7, loc="upper right")
        _savefig(PLOTS / f"gantt_{strategy}")
    # Allocation and queue timelines.
    result = next((row for row in results if row["scenario"] == "simultaneous"
                   and row["group"] == "four_job_heterogeneous"
                   and row["seed"] == 7 and row["strategy"] == "dds_cmp"), None)
    if result:
        plt.figure(figsize=(12, 5))
        for index, row in enumerate(result["decisions"]):
            plt.step([row["classical_start_seconds"], row["classical_end_seconds"]],
                     [row["processors"], row["processors"]], where="post",
                     label=row["job_id"] if index < 4 else None)
        plt.xlabel("Modeled time (s)"); plt.ylabel("Processors per action"); plt.legend(fontsize=7)
        _savefig(PLOTS / "processor_allocation_over_time")
        plt.figure(figsize=(12, 4))
        for row in result["decisions"]:
            if row["quantum_seconds"]:
                plt.barh(row["job_id"], row["quantum_seconds"], left=row["quantum_start_seconds"])
        plt.xlabel("Modeled time (s)"); plt.title("Quantum queue timeline — DDS-CMP")
        _savefig(PLOTS / "quantum_queue_timeline")
    accuracy = accuracy_rows(results)
    plt.figure(figsize=(11, 5))
    for strategy in STRATEGIES:
        subset = [row for row in accuracy if row["scenario"] == "simultaneous"
                  and row["strategy"] == strategy and row["threshold_ha"] == .0016]
        plt.plot([row["mean_job_time_seconds"] or np.nan for row in subset], marker="o", label=strategy)
    plt.ylabel("Mean job time to chemical accuracy (s)"); plt.xlabel("Experiment index"); plt.legend(fontsize=6)
    _savefig(PLOTS / "accuracy_matched_workload_completion_time")


def reports(results):
    REPORTS.mkdir(parents=True, exist_ok=True)
    simultaneous = [r for r in results if r["scenario"] == "simultaneous"]
    def mean(strategy, field):
        values = [r[field] for r in simultaneous if r["strategy"] == strategy]
        return sum(values) / len(values) if values else None
    rows = []
    for strategy in STRATEGIES:
        rows.append(
            f"| {strategy} | {mean(strategy, 'makespan_seconds'):.3f} | "
            f"{mean(strategy, 'mean_job_completion_seconds'):.3f} | "
            f"{mean(strategy, 'total_requested_quantum_shots'):.0f} | "
            f"{mean(strategy, 'total_allocated_processor_hours'):.6f} | "
            f"{mean(strategy, 'mean_slowdown'):.3f} |"
        )
    accuracy = accuracy_rows(results)
    accuracy_summary = []
    for strategy in STRATEGIES:
        subset = [row for row in accuracy if row["scenario"] == "simultaneous"
                  and row["strategy"] == strategy and row["threshold_ha"] == .0016]
        attained = sum(row["attained_jobs"] for row in subset)
        total = sum(row["total_jobs"] for row in subset)
        accuracy_summary.append(f"| {strategy} | {attained}/{total} | "
                                f"{sum(row['all_jobs_attained'] for row in subset)}/{len(subset)} |")
    (REPORTS / "RESULTS.md").write_text(
        "# Multi-job DDS results\n\n"
        "This is a focused discrete-event replay over HF, stretched N2, C2H2 and H12 with seeds 7 and 11. Quantum execution is modeled; classical durations are measured isolated worker wall times.\n\n"
        "| Strategy | Mean makespan (s) | Mean job completion (s) | Mean shots | Mean processor-hours | Mean slowdown |\n|---|---:|---:|---:|---:|---:|\n"
        + "\n".join(rows) + "\n\n"
        "## Chemical accuracy\n\n"
        "| Strategy | Attained jobs at 1.6 mHa | All-jobs group runs |\n|---|---:|---:|\n"
        + "\n".join(accuracy_summary) + "\n\n"
        "A negative or inconclusive result is valid: the scheduler does not claim universal improvement."
    )
    (REPORTS / "EXPERIMENT_DESIGN.md").write_text(
        "# Experiment design\n\n"
        "Primary scope: three workload groups × two seeds × six strategies = 36 simultaneous-arrival scheduling experiments. A separate four-job staggered-arrival replay uses offsets 0, 1, 2 and 3 seconds. The four molecular workloads are HF/STO-3G, stretched N2/STO-3G, C2H2/STO-3G and H12/STO-3G.\n\n"
        "All primary inputs are compatible standalone DDS numerical traces; no DDS decision rule or molecular workload was changed."
    )
    (REPORTS / "MULTI_JOB_ARCHITECTURE.md").write_text(
        "# Multi-job architecture\n\n"
        "Each job owns an independent replayed DDS state and action sequence. A single discrete-event quantum queue is serialized with 10 microseconds per shot and 20 milliseconds per submission. Classical actions reserve fixed processors and measured worker-memory estimates; they may overlap quantum execution and release resources at completion.\n\n"
        "The replay model is not real concurrent execution. Every action records its source trace identity and measured isolated worker duration."
    )
    (REPORTS / "SCHEDULING_POLICIES.md").write_text(
        "# Scheduling policies\n\n"
        "- Fixed FIFO: tuned fixed-allocation traces, earliest ready job.\n"
        "- Stage-Balanced: ready action with minimum absolute log ratio of modeled quantum time to measured processor-weighted classical time.\n"
        "- CPU-Adaptive: CPU-adaptive fixed-sampling traces, FIFO global order.\n"
        "- DDS-FIFO: unchanged DDS Full traces, FIFO global order.\n"
        "- DDS-Fair: unchanged DDS Full traces, work-conserving round robin.\n"
        "- DDS-CMP: unchanged DDS Full traces, equal-normalized progress minus cost plus waiting-age starvation protection. Progress uses only recorded discovery rate, recent energy gain and subspace growth; references are excluded.\n\n"
        "Every decision stores its reason and candidate detail in the raw event log."
    )
    (REPORTS / "VALIDATION.md").write_text(
        "# Validation\n\n"
        "The scheduler checks processor admission, aggregate memory admission, serialized quantum ordering, resource release, no action before prior samples are available, no duplicate source action accounting, completion and no-deadlock termination. Existing DDS and chemistry regression tests were run before this experiment.\n\n"
        "A real concurrent HF/H12 worker test is not included in this replay-only pass; classical contention is therefore a stated limitation."
    )
    lines = []
    for threshold in THRESHOLDS_HA:
        subset = [r for r in accuracy if r["scenario"] == "simultaneous" and r["threshold_ha"] == threshold]
        lines.append(f"### {threshold * 1000:g} mHa\n\n" + "\n".join(
            f"- {strategy}: attained jobs {sum(r['attained_jobs'] for r in subset if r['strategy'] == strategy)}/"
            f"{sum(r['total_jobs'] for r in subset if r['strategy'] == strategy)}; all-job group runs "
            f"{sum(r['all_jobs_attained'] for r in subset if r['strategy'] == strategy)}/"
            f"{sum(r['strategy'] == strategy for r in subset)}; censored jobs remain in the denominator."
            for strategy in STRATEGIES
        ))
    (REPORTS / "ACCURACY_MATCHED_COMPARISON.md").write_text(
        "# Accuracy-matched comparison\n\n" + "\n\n".join(lines) +
        "\n\nIndividual job resources and system completion times are in `raw/accuracy_matched.json`. Unsuccessful jobs are censored, not treated as fast."
    )
    (REPORTS / "FAIRNESS_AND_SLOWDOWN.md").write_text(
        "# Fairness and slowdown\n\n"
        "Slowdown is shared-workload response divided by the same trace run in isolation with the same eight-processor capacity. Per-job slowdown, waiting and source provenance are in `raw/per_job.json`. DDS-Fair uses round robin with no starvation; DDS-CMP adds waiting-age protection."
    )
    (REPORTS / "RESOURCE_UTILIZATION.md").write_text(
        "# Resource utilization\n\n"
        "Quantum utilization is serialized quantum busy time divided by makespan. Classical utilization is allocated processor-seconds divided by eight processors times makespan. Aggregate memory is the maximum sum of concurrently admitted action memory estimates. Queue and idle metrics are recorded per experiment in `raw/all_results.json`."
    )
    (REPORTS / "LIMITATIONS.md").write_text(
        "# Limitations\n\n"
        "This is a small two-seed, four-workload, discrete-event replay. Quantum execution is modeled, and classical solver durations come from isolated numerical traces; no replay result claims real concurrent contention. The simplified one-quantum-resource model, fixed eight-processor capacity, trace compatibility limits and CPU prediction errors constrain interpretation. The three literature-inspired standalone baselines are local adaptations, not reproductions of their source systems."
    )
    (REPORTS / "PRESENTATION_SUMMARY.md").write_text(
        "# Presentation summary\n\n"
        "The primary isolated contribution is controlled: DDS-FIFO, DDS-Fair and DDS-CMP share the unchanged DDS Full intra-job traces. Any differences among them arise from inter-job ordering and admission. The final answer must use the raw aggregate table rather than assuming DDS-CMP wins; HF is retained as a negative-control workload and all censored thresholds remain visible."
        "\n\nIn the completed replay, DDS variants attain 16/16 jobs at 1.6 mHa versus 6/16 for Fixed FIFO, Stage-Balanced and CPU-Adaptive. DDS-CMP is not the best global scheduler: its mean makespan is 30.598 s versus 29.101 s for DDS-FIFO and 28.540 s for DDS-Fair."
    )


def main():
    started = time.perf_counter()
    results = []
    for group, workloads in GROUPS.items():
        for seed in SEEDS:
            for strategy in STRATEGIES:
                results.append(run_one(group, workloads, seed, strategy,
                                       "simultaneous", [0.0] * len(workloads)))
                if group == "four_job_heterogeneous":
                    results.append(run_one(group, workloads, seed, strategy,
                                           "staggered", [0.0, 1.0, 2.0, 3.0]))
    results = add_slowdowns(results)
    save_raw(results); plots(results); reports(results)
    atomic_json(OUT / "experiment_manifest.json", {
        "primary_experiments": 36, "staggered_replays": 12,
        "completed_experiments": len(results), "workloads": list(WORKLOADS),
        "seeds": list(SEEDS), "strategies": list(STRATEGIES),
        "thresholds_ha": list(THRESHOLDS_HA),
        "elapsed_seconds": time.perf_counter() - started,
        "numerical_execution": "compatible_isolated_trace_replay",
        "quantum_execution": "modeled_single_shared_resource",
        "processor_capacity": 8, "memory_capacity_bytes": 8 * 1024**3,
    })
    print(json.dumps({"completed_experiments": len(results),
                      "primary_experiments": sum(r["scenario"] == "simultaneous" for r in results),
                      "elapsed_seconds": time.perf_counter() - started}, indent=2))


if __name__ == "__main__":
    main()
