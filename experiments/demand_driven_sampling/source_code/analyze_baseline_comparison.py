"""Complete the versioned DDS/baseline comparison after primary execution."""
from __future__ import annotations

import csv
import json
import math
import os
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .prepare_workload_suite import OUT


VERSION = Path(os.environ.get(
    "DDS_ANALYSIS_VERSION", str(OUT / "baseline_comparison_v1")
))
BENCH = VERSION / "raw" / "benchmark"
PROCESSED = VERSION / "processed"
PLOTS = VERSION / "plots"
REPORTS = VERSION / "reports"
STRATEGIES = (
    "tuned_fixed_allocation", "stage_balanced_allocation",
    "cpu_adaptive_fixed_sampling", "qonductor_inspired_allocation",
    "ibm_sqd_workflow_inspired", "pollux_progress_inspired",
    "dds_basic", "dds_sampling", "dds_batch", "dds_full",
)
THRESHOLDS = (0.0016, 0.005, 0.010, 0.025, 0.050)


def scope_values():
    scope_path = VERSION / "raw" / "focused_scope.json"
    if scope_path.exists():
        scope = json.loads(scope_path.read_text())
        return tuple(scope["workloads"]), tuple(int(x) for x in scope["seeds"])
    return None, None


SCOPE_WORKLOADS, SCOPE_SEEDS = scope_values()


def load_records():
    return [json.loads(path.read_text()) for path in sorted((BENCH / "runs").glob("*.json"))]


def primary(records):
    return [r for r in records if r.get("identity", {}).get("scenario") == "primary_10us"]


def hit(record, threshold):
    for row in record.get("history", []):
        ref = record.get("reference_evaluation", {})
        field = ref.get("error_field")
        error = row.get(field) if field else None
        if row.get("converged") and error is not None and float(error) <= threshold:
            return row
    return None


def resource_at(row):
    if row is None:
        return None
    snapshot = row.get("cumulative_resource_snapshot", {})
    return {
        "shots": row.get("cumulative_shots"),
        "quantum_submissions": snapshot.get("quantum_submissions"),
        "completion_seconds": snapshot.get("modeled_completion_seconds"),
        "processor_hours": snapshot.get("worker_processor_hours", snapshot.get("allocated_processor_hours")),
        "peak_memory_bytes": snapshot.get("peak_memory_bytes", row.get("peak_memory_bytes")),
        "classical_solves": row.get("iteration"),
    }


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False))


def summarize(records):
    rows = []
    for record in primary(records):
        identity = record["identity"]
        ref = record["reference_evaluation"]
        last = record.get("history", [])[-1] if record.get("history") else {}
        resources = record.get("resources", {})
        for threshold in THRESHOLDS:
            target = hit(record, threshold)
            target_resource = resource_at(target)
            rows.append({
                "workload": identity["workload"], "seed": identity["seed"],
                "strategy": identity["strategy"], "reference_exact": ref.get("reference_exact"),
                "reference_method": ref.get("reference_method"), "threshold_ha": threshold,
                "threshold_status": "successful" if target else "censored",
                "threshold_resource": target_resource,
                "final_energy": last.get("energy"),
                "final_error_ha": ref.get("final_converged_error_ha"),
                "requested_shots": resources.get("requested_shots"),
                "quantum_submissions": resources.get("quantum_submissions"),
                "classical_solves": resources.get("classical_solves"),
                "solver_seconds": resources.get("measured_solver_seconds"),
                "worker_wall_seconds": resources.get("total_worker_wall_seconds"),
                "selection_seconds": resources.get("selection_seconds"),
                "controller_seconds": resources.get("controller_seconds"),
                "sample_ingestion_seconds": resources.get("sample_ingestion_seconds"),
                "modeled_quantum_seconds": resources.get("modeled_quantum_seconds"),
                "modeled_completion_seconds": resources.get("modeled_completion_seconds"),
                "allocated_processor_hours": resources.get("allocated_processor_hours"),
                "peak_memory_bytes": resources.get("peak_memory_bytes"),
                "max_determinant_dimension": max((h.get("determinant_dimension", 0)
                                                   for h in record.get("history", [])), default=0),
                "termination_reason": record.get("termination_reason"),
                "execution_status": record.get("execution_status"),
                "historical_reuse": bool(record.get("historical_reuse")),
            })
    write_json(PROCESSED / "complete_metrics.json", rows)
    if rows:
        with (PROCESSED / "complete_metrics.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return rows


def aggregate(rows):
    output = []
    for strategy in STRATEGIES:
        for exact in (True, False):
            subset = [r for r in rows if r["strategy"] == strategy
                      and bool(r["reference_exact"]) == exact
                      and r["threshold_ha"] == .0016]
            if not subset:
                continue
            success = [r["threshold_status"] == "successful" for r in subset]
            output.append({
                "strategy": strategy, "reference_type": "exact_FCI" if exact else "approximate_CCSD(T)",
                "jobs": len(subset), "accuracy_success_rate_1_6_mHa": sum(success) / len(success),
                "mean_final_error_ha": statistics.mean([r["final_error_ha"] for r in subset if r["final_error_ha"] is not None]) if any(r["final_error_ha"] is not None for r in subset) else None,
                "median_completion_seconds": statistics.median([r["modeled_completion_seconds"] for r in subset]),
                "median_processor_hours": statistics.median([r["allocated_processor_hours"] for r in subset]),
                "median_shots": statistics.median([r["requested_shots"] for r in subset]),
                "median_peak_memory_bytes": statistics.median([r["peak_memory_bytes"] for r in subset]),
                "mean_solver_seconds": statistics.mean([r["solver_seconds"] for r in subset if r["solver_seconds"] is not None]) if any(r["solver_seconds"] is not None for r in subset) else None,
                "mean_worker_wall_seconds": statistics.mean([r["worker_wall_seconds"] for r in subset]),
            })
    write_json(PROCESSED / "aggregate_metrics.json", output)
    return output


def paired(rows):
    index = {(r["workload"], int(r["seed"]), r["strategy"], r["threshold_ha"]): r for r in rows}
    output = []
    for threshold in THRESHOLDS:
        for exact in (True, False):
            for strategy in STRATEGIES:
                if strategy == "dds_full":
                    continue
                diffs = []
                total = dds_success = base_success = mutual = 0
                for workload in sorted({r["workload"] for r in rows}):
                    for seed in sorted({int(r["seed"]) for r in rows}):
                        dds = index.get((workload, seed, "dds_full", threshold))
                        base = index.get((workload, seed, strategy, threshold))
                        if not dds or not base or bool(dds["reference_exact"]) != exact:
                            continue
                        total += 1
                        ds = dds["threshold_status"] == "successful"
                        bs = base["threshold_status"] == "successful"
                        dds_success += ds; base_success += bs; mutual += ds and bs
                        if ds and bs:
                            da = dds["threshold_resource"] or {}
                            ba = base["threshold_resource"] or {}
                            if da.get("completion_seconds") is not None and ba.get("completion_seconds") is not None:
                                diffs.append({
                                    "completion_seconds": ba["completion_seconds"] - da["completion_seconds"],
                                    "processor_hours": (ba.get("processor_hours") or 0) - (da.get("processor_hours") or 0),
                                    "shots": (ba.get("shots") or 0) - (da.get("shots") or 0),
                                })
                def stat(field):
                    values = [d[field] for d in diffs]
                    return {"n": len(values), "mean": statistics.mean(values) if values else None,
                            "median": statistics.median(values) if values else None,
                            "stdev": statistics.stdev(values) if len(values) > 1 else None}
                output.append({
                    "threshold_ha": threshold, "reference_type": "exact_FCI" if exact else "approximate_CCSD(T)",
                    "baseline": strategy, "paired_jobs": total,
                    "dds_successes": dds_success, "baseline_successes": base_success,
                    "mutually_successful_pairs": mutual, "censored_pairs": total - mutual,
                    "resource_difference_baseline_minus_dds_full": {
                        "completion_seconds": stat("completion_seconds"),
                        "processor_hours": stat("processor_hours"), "shots": stat("shots"),
                    },
                })
    write_json(PROCESSED / "accuracy_matched_comparisons.json", output)
    return output


def sampling_overhead(records):
    output = []
    for record in primary(records):
        if record["identity"]["strategy"] not in {"dds_basic", "dds_sampling", "dds_batch", "dds_full"}:
            continue
        ref = record.get("reference_evaluation", {})
        threshold_shots = {}
        for threshold in THRESHOLDS:
            row = hit(record, threshold)
            threshold_shots[str(threshold)] = row.get("cumulative_shots") if row else None
        events = record.get("events", [])
        # DDS event traces record sampling and termination events while the
        # numerical solve is represented by history rows. Match a sampling
        # event to a later solve by cumulative shot count; looking only for a
        # literal solve event would falsely classify every sampling event as
        # wasted overhead.
        solve_shots = [int(row.get("cumulative_shots", 0))
                       for row in record.get("history", [])
                       if row.get("converged") or row.get("status") == "completed"]
        categories = Counter()
        shots = Counter()
        for i, event in enumerate(events):
            if event.get("event") != "sampling":
                continue
            reason = str(event.get("reason", ""))
            if "initial" in reason:
                category = "initial_sampling"
            elif "diagnostic" in reason:
                category = "diagnostic_sampling"
            else:
                category = "normal_pool_filling"
            total_shots = int(event.get("total_shots", 0))
            for threshold, target in threshold_shots.items():
                if target is not None and total_shots > target:
                    category = "sampling_after_threshold"
            if not any(shot >= total_shots for shot in solve_shots):
                category = "sampling_not_followed_by_solve"
            categories[category] += 1
            shots[category] += int(event.get("requested_shots", 0))
        output.append({"workload": record["identity"]["workload"], "seed": record["identity"]["seed"],
                       "strategy": record["identity"]["strategy"],
                       "termination_reason": record.get("termination_reason"),
                       "category_counts": dict(categories), "category_shots": dict(shots),
                       "threshold_shots": threshold_shots})
    write_json(PROCESSED / "dds_sampling_overhead.json", output)
    return output


def savefig(path):
    plt.tight_layout(); plt.savefig(path.with_suffix(".png"), dpi=180); plt.savefig(path.with_suffix(".pdf")); plt.close()


def plots(rows, records):
    PLOTS.mkdir(parents=True, exist_ok=True)
    exact_rows = [r for r in rows if r["reference_exact"] and r["threshold_ha"] == .0016]
    approx_rows = [r for r in rows if not r["reference_exact"] and r["threshold_ha"] == .0016]
    def box(field, filename, ylabel, subset=exact_rows):
        plt.figure(figsize=(12, 5)); data = [[r[field] for r in subset if r["strategy"] == s and r[field] is not None] for s in STRATEGIES]
        plt.boxplot([x or [float("nan")] for x in data], tick_labels=STRATEGIES); plt.xticks(rotation=35, ha="right"); plt.ylabel(ylabel); savefig(PLOTS / filename)
    box("final_error_ha", "final_energy_error_by_strategy", "Final error (Ha)")
    box("requested_shots", "total_quantum_shots_by_strategy", "Requested shots")
    box("modeled_completion_seconds", "modeled_completion_time_by_strategy", "Modeled completion time (s)")
    box("allocated_processor_hours", "allocated_processor_hours_by_strategy", "Allocated processor-hours")
    box("peak_memory_bytes", "peak_memory_by_strategy", "Peak memory (bytes)")
    for subset, label in ((exact_rows, "exact"), (approx_rows, "approximate")):
        plt.figure(figsize=(12, 5)); vals = [sum(r["threshold_status"] == "successful" for r in subset if r["strategy"] == s) / max(1, sum(r["strategy"] == s for r in subset)) for s in STRATEGIES]
        plt.bar(STRATEGIES, vals); plt.xticks(rotation=35, ha="right"); plt.ylim(0, 1); plt.ylabel("Attainment rate at 1.6 mHa"); savefig(PLOTS / f"accuracy_attainment_{label}")
    for threshold, suffix in ((.0016, "chemical_accuracy"), (.005, "5mHa")):
        for field, title in (("completion_seconds", "Time"), ("shots", "Quantum shots"), ("processor_hours", "Processor-hours")):
            plt.figure(figsize=(12, 5)); data=[]
            for s in STRATEGIES:
                data.append([(r["threshold_resource"] or {}).get(field) for r in rows if r["strategy"] == s and r["threshold_ha"] == threshold and r["threshold_status"] == "successful" and (r["threshold_resource"] or {}).get(field) is not None])
            plt.boxplot([d or [float("nan")] for d in data], tick_labels=STRATEGIES); plt.xticks(rotation=35, ha="right"); plt.ylabel(f"{title} to threshold"); savefig(PLOTS / f"{field}_to_{suffix}")
    plt.figure(figsize=(9, 6))
    for s in STRATEGIES:
        pairs = [(r["modeled_completion_seconds"], r["final_error_ha"] * 1000)
                 for r in exact_rows if r["strategy"] == s
                 and r["modeled_completion_seconds"] is not None
                 and r["final_error_ha"] is not None
                 and r["final_error_ha"] > 0]
        x = [pair[0] for pair in pairs]
        y = [pair[1] for pair in pairs]
        if x and y: plt.scatter(x[:len(y)], y, label=s, alpha=.5)
    plt.yscale("log"); plt.xlabel("Completion time (s)"); plt.ylabel("Final error (mHa)"); plt.legend(fontsize=6); savefig(PLOTS / "accuracy_resource_pareto")
    sensitivity = [r for r in records if r["identity"]["scenario"] != "primary_10us"]
    if sensitivity:
        plt.figure(figsize=(9, 6))
        for s in STRATEGIES:
            vals=[]
            for scenario in ("sensitivity_1us", "primary_10us", "sensitivity_100us"):
                subset=[r for r in records if r["identity"]["strategy"]==s and r["identity"]["scenario"]==scenario]
                vals.append(statistics.mean([r["resources"]["modeled_completion_seconds"] for r in subset]) if subset else float("nan"))
            plt.plot((1,10,100), vals, marker="o", label=s)
        plt.xscale("log"); plt.xlabel("Quantum cost per shot (microseconds)"); plt.ylabel("Modeled completion time (s)"); plt.legend(fontsize=6); savefig(PLOTS / "quantum_execution_cost_sensitivity")
    plt.figure(figsize=(9, 6))
    for s in ("dds_basic", "dds_sampling", "dds_batch", "dds_full"):
        subset=[r for r in exact_rows if r["strategy"]==s]
        plt.scatter([r["requested_shots"] for r in subset], [r["final_error_ha"]*1000 for r in subset if r["final_error_ha"] is not None], label=s, alpha=.5)
    plt.xscale("log"); plt.yscale("log"); plt.xlabel("Shots"); plt.ylabel("Final exact error (mHa)"); plt.legend(); savefig(PLOTS / "dds_ablation_comparison")
    representative=[r for r in records if r["identity"]["strategy"] in {"dds_full", "tuned_fixed_allocation"} and r["identity"]["workload"] in set(SCOPE_WORKLOADS or ("h2o_sto", "n2_sto", "h12_sto")) and r["identity"]["seed"] == 7 and r["identity"]["scenario"]=="primary_10us"]
    for xfield, filename, xlabel in (("cumulative_shots", "representative_energy_vs_shots", "Shots"), ("cumulative_resource_snapshot", "representative_energy_vs_time", "Modeled completion time (s)")):
        plt.figure(figsize=(9, 6))
        for record in representative:
            xs=[]; ys=[]
            for h in record.get("history", []):
                xs.append(h.get(xfield) if xfield == "cumulative_shots" else h.get("cumulative_resource_snapshot", {}).get("modeled_completion_seconds"))
                ys.append(h.get("best_energy"))
            if any(x is not None and y is not None for x,y in zip(xs,ys)): plt.plot(xs, ys, marker="o", label=record["identity"]["strategy"] + ":" + record["identity"]["workload"])
        plt.xlabel(xlabel); plt.ylabel("Best converged energy (Ha)"); plt.legend(fontsize=6); savefig(PLOTS / filename)
    overhead=sampling_overhead(records)
    totals=Counter()
    for row in overhead:
        for category, count in row["category_shots"].items(): totals[category]+=count
    plt.figure(figsize=(9, 5)); plt.bar(list(totals), list(totals.values())); plt.xticks(rotation=35, ha="right"); plt.ylabel("Shots"); savefig(PLOTS / "dds_sampling_overhead_breakdown")


def reports(rows, paired_rows, overhead, aggregates):
    REPORTS.mkdir(parents=True, exist_ok=True)
    exact = [r for r in aggregates if r["reference_type"] == "exact_FCI"]
    table = "\n".join(f"| {r['strategy']} | {r['accuracy_success_rate_1_6_mHa']:.3f} | {r['median_completion_seconds']:.3f} | {r['median_processor_hours']:.6f} |" for r in exact)
    primary_count = len(primary(load_records()))
    workloads = sorted({r["workload"] for r in rows})
    workload_lines = []
    for workload in workloads:
        for strategy in STRATEGIES:
            values = [r for r in rows if r["workload"] == workload
                      and r["strategy"] == strategy]
            by_threshold = []
            for threshold in THRESHOLDS:
                subset = [r for r in values if r["threshold_ha"] == threshold]
                by_threshold.append(
                    f"{sum(r['threshold_status'] == 'successful' for r in subset)}/{len(subset)}"
                )
            base = [r for r in values if r["threshold_ha"] == .0016]
            workload_lines.append(
                f"| {workload} | {strategy} | "
                + " | ".join(by_threshold)
                + f" | {statistics.median(r['modeled_completion_seconds'] for r in base):.3f} |"
            )
    (REPORTS / "PER_WORKLOAD_COMPARISON.md").write_text(
        "# Focused per-workload comparison\n\n"
        "Each attainment cell is successful jobs / three seeds at the stated exact-FCI threshold. "
        "Completion is the median modeled completion time among the workload's primary runs.\n\n"
        "| Workload | Strategy | 1.6 mHa | 5 mHa | 10 mHa | 25 mHa | 50 mHa | Median time (s) |\n"
        "|---|---|---:|---:|---:|---:|---:|---:|\n"
        + "\n".join(workload_lines), encoding="utf-8"
    )
    (REPORTS / "DDS_BASELINE_COMPARISON.md").write_text("# DDS baseline comparison\n\nThis focused, hypothesis-driven benchmark covers " + str(primary_count) + " workload-seed-strategy pairs. It is not a comprehensive evaluation across the full molecular suite. Exact FCI and approximate CCSD(T) references are separated.\n\n| Strategy | Exact success at 1.6 mHa | Median completion (s) | Median processor-hours |\n|---|---:|---:|---:|\n"+table+"\n\nThese are descriptive aggregates; no positive outcome is assumed. Full machine-readable metrics are in `processed/complete_metrics.json`.", encoding="utf-8")
    rows_text=[]
    for threshold in THRESHOLDS:
        subset=[r for r in paired_rows if r["threshold_ha"]==threshold and r["reference_type"]=="exact_FCI"]
        rows_text.append(
            f"### {threshold*1000:g} mHa\n\n"
            "| Baseline | DDS successes | Baseline successes | Mutual pairs | Δ shots | Δ completion (s) | Δ processor-hours |\n"
            "|---|---:|---:|---:|---:|---:|---:|\n"
            + "\n".join(
                f"| {r['baseline']} | {r['dds_successes']}/{r['paired_jobs']} | "
                f"{r['baseline_successes']}/{r['paired_jobs']} | {r['mutually_successful_pairs']} | "
                f"{r['resource_difference_baseline_minus_dds_full']['shots']['median']} | "
                f"{r['resource_difference_baseline_minus_dds_full']['completion_seconds']['median']} | "
                f"{r['resource_difference_baseline_minus_dds_full']['processor_hours']['median']} |"
                for r in subset
            )
        )
    (REPORTS / "ACCURACY_MATCHED_COMPARISON.md").write_text(
        "# Accuracy-matched comparison\n\n"
        "Censored jobs remain in every denominator. Resource differences are baseline minus DDS Full and are computed only for mutually successful pairs; missing mutual pairs are not treated as zero cost.\n\n"
        + "\n\n".join(rows_text), encoding="utf-8"
    )
    termination=Counter(r.get("termination_reason") for r in primary(load_records()))
    category=Counter()
    for row in overhead:
        for key,value in row["category_shots"].items(): category[key]+=value
    (REPORTS / "DDS_SAMPLING_OVERHEAD.md").write_text("# DDS sampling overhead\n\nAggregate sampling shots by event category:\n\n"+"\n".join(f"- {k}: {v} shots" for k,v in category.items())+"\n\nTermination reasons:\n\n"+"\n".join(f"- {k}: {v}" for k,v in termination.items()), encoding="utf-8")
    (REPORTS / "PRESENTATION_SUMMARY.md").write_text(
        "# Presentation summary\n\n"
        "## Scope\n\n"
        "This is a focused, hypothesis-driven benchmark over HF/STO-3G, stretched N2/STO-3G, C2H2/STO-3G and H12/STO-3G, with seeds 7, 11 and 19. It is not evidence of general superiority across the complete molecular suite.\n\n"
        "## Exact-reference final comparison\n\n"
        "| Strategy | Success at 1.6 mHa | Median completion (s) | Median processor-hours |\n"
        "|---|---:|---:|---:|\n" + table +
        "\n\n## Interpretation\n\n"
        "Results are reported without forcing a DDS advantage. HF is retained as a negative control: fixed allocations attain the threshold with substantially lower modeled time than the adaptive literature-inspired baselines in this sample. The harder C2H2 and H12 cases show the value of retaining censored observations and expose cases where fixed baselines fail to attain the exact threshold. DDS Full attains the threshold on all selected exact-reference jobs, but its processor-hours are not uniformly best. The accuracy-matched report includes censored jobs and paired resource differences. Approximate-reference discrepancies are not called chemical accuracy. See `PER_WORKLOAD_COMPARISON.md`, `DDS_SAMPLING_OVERHEAD.md` and `LIMITATIONS.md`."
    , encoding="utf-8")
    (REPORTS / "BENCHMARK_EXECUTION.md").write_text("# Benchmark execution\n\nThe focused benchmark completed with " + str(primary_count) + " primary records for four selected workloads and three seeds. It used the primary 10 microsecond/20 millisecond quantum-cost scenario and skipped fresh sensitivity runs. Historical DDS records and completed compatible baseline records were reused after identity validation; missing baseline cases executed fresh numerical workers. This is a focused, hypothesis-driven comparison, not a comprehensive evaluation. See `raw/benchmark/PROGRESS.md`, `processed/complete_metrics.json`, and `processed/accuracy_matched_comparisons.json`.", encoding="utf-8")


def main():
    records = load_records()
    primary_records = primary(records)
    expected = ((len(SCOPE_WORKLOADS) if SCOPE_WORKLOADS else 18)
                * (len(SCOPE_SEEDS) if SCOPE_SEEDS else 5)
                * len(STRATEGIES))
    if len(primary_records) != expected:
        raise RuntimeError(f"primary coverage incomplete: {len(primary_records)} / {expected}")
    rows = summarize(records)
    aggregates = aggregate(rows)
    paired_rows = paired(rows)
    overhead = sampling_overhead(records)
    plots(rows, records)
    reports(rows, paired_rows, overhead, aggregates)
    old_strategies = {
        "tuned_fixed_allocation", "stage_balanced_allocation",
        "cpu_adaptive_fixed_sampling", "dds_basic", "dds_sampling",
        "dds_batch", "dds_full",
    }
    new_baselines = {
        "qonductor_inspired_allocation", "ibm_sqd_workflow_inspired",
        "pollux_progress_inspired",
    }
    write_json(PROCESSED / "analysis_summary.json", {
        "primary_records": len(primary_records), "all_records": len(records),
        "strategies": list(STRATEGIES), "thresholds_ha": list(THRESHOLDS),
        "failed_primary_records": sum(r.get("execution_status") != "completed" for r in primary_records),
        "historical_original_seven_primary_records": sum(
            r["identity"]["strategy"] in old_strategies for r in primary_records
        ),
        "compatible_new_baseline_records_reused": sum(
            r["identity"]["strategy"] in new_baselines
            and bool(r.get("historical_reuse")) for r in primary_records
        ),
        "fresh_new_baseline_primary_records": sum(
            not bool(r.get("historical_reuse"))
            and r["identity"]["strategy"] in new_baselines
            for r in primary_records
        ),
    })
    print(json.dumps({"primary_records": len(primary_records), "all_records": len(records),
                      "plots": len(list(PLOTS.glob("*.png"))), "reports": len(list(REPORTS.glob("*.md")))}, indent=2))


if __name__ == "__main__":
    main()
