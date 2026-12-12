"""Offline BAPS evaluation, oracle headroom analysis and plots."""
from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .harness import OUT, QUANTUM_COSTS, SEEDS, THRESHOLD, WORKLOADS, cache


def ref(name):
    return json.loads((cache(name) / "evaluation.json").read_text())


def completion(row, quantum_cost=10e-6):
    return (float(row.get("worker_wall_seconds") or row.get("logical_execution_seconds") or row.get("solver_seconds") or 0.0)
            + float(row.get("cumulative_shots", row.get("shots", 0))) * quantum_cost + .02)


def evaluate_policy_runs():
    runs = json.loads((OUT / "raw" / "policy_runs.json").read_text())
    rows = []
    for run in runs:
        reference = ref(run["workload"])
        exact = bool(reference.get("exact_within_basis", False))
        energy_error = "exact_error_ha" if exact else "approximate_discrepancy_ha"
        for index, item in enumerate(run["history"], 1):
            item = dict(item)
            item["iteration"] = index
            item[energy_error] = (abs(float(item["energy"]) - float(reference["energy"]))
                                  if item.get("converged") and item.get("energy") is not None else None)
            item.update({"workload": run["workload"], "seed": run["seed"],
                         "policy": run["policy"], "reference_exact": exact,
                         "reference_method": reference.get("method"),
                         "termination_reason": run["termination_reason"]})
            rows.append(item)
    atomic = OUT / "processed" / "policy_evaluation.json"
    atomic.parent.mkdir(parents=True, exist_ok=True); atomic.write_text(json.dumps(rows, indent=2, allow_nan=False))
    return runs, rows


def first_target(history, reference, threshold=THRESHOLD):
    for row in history:
        if row.get("converged") and row.get("energy") is not None:
            if abs(float(row["energy"]) - float(reference["energy"])) <= threshold:
                return row
    return None


def oracle_headroom(runs):
    rows = []
    groups = {}
    for run in runs:
        groups.setdefault((run["workload"], run["seed"]), []).append(run)
    for key, candidates in groups.items():
        reference = ref(key[0])
        fixed = next((r for r in candidates if r["policy"] == "fixed"), None)
        fixed_hit = first_target(fixed["history"], reference) if fixed else None
        fixed_cost = completion(fixed_hit or fixed["history"][-1]) if fixed else None
        observations = []
        for run in candidates:
            for item in run["history"]:
                if item.get("converged") and item.get("energy") is not None:
                    error = abs(float(item["energy"]) - float(reference["energy"]))
                    if error <= THRESHOLD:
                        observations.append((completion(item), run["policy"], item))
        one_shot = min(observations, default=(None, None, None), key=lambda x: x[0] or float("inf"))
        geometric = next((r for r in candidates if r["policy"] == "geometric"), None)
        geometric_cost = None
        if geometric:
            total = 0.0
            for item in geometric["history"]:
                total += completion(item)
                if item.get("converged") and abs(float(item["energy"]) - float(reference["energy"])) <= THRESHOLD:
                    geometric_cost = total; break
        rows.append({
            "workload": key[0], "seed": key[1], "reference_exact": reference.get("exact_within_basis", False),
            "fixed_cost": fixed_cost, "one_shot_oracle_cost": one_shot[0],
            "nested_ladder_oracle_cost": geometric_cost,
            "fixed_error_ha": (abs(float(fixed_hit["energy"]) - float(reference["energy"])) if fixed_hit else None),
            "one_shot_headroom": (1 - one_shot[0] / fixed_cost if fixed_cost and one_shot[0] else None),
            "nested_headroom": (1 - geometric_cost / fixed_cost if fixed_cost and geometric_cost else None),
        })
    (OUT / "processed" / "oracle_headroom.json").write_text(json.dumps(rows, indent=2, allow_nan=False))
    return rows


def scheduler_replay(runs):
    jobs = []
    for run in runs:
        if run["policy"] != "fixed":
            continue
        reference = ref(run["workload"]); hit = first_target(run["history"], reference)
        jobs.append({"job": f"{run['workload']}:{run['seed']}", "duration": completion(hit or run["history"][-1])})
    fifo = sum(x["duration"] for x in jobs)
    # A perfect-information list schedule with four identical CPU slots is a
    # useful replay comparison, not an optimality claim.
    slots = [0.0] * 4
    for job in sorted(jobs, key=lambda x: x["duration"], reverse=True):
        slot = min(range(4), key=slots.__getitem__); slots[slot] += job["duration"]
    result = {"jobs": len(jobs), "fifo_serial_time": fifo,
              "perfect_information_four_slot_makespan": max(slots),
              "ordering_policy": "FIFO versus duration-aware hindsight replay"}
    (OUT / "processed" / "scheduler_replay.json").write_text(json.dumps(result, indent=2))
    return result


def plots(discovery, runs, eval_rows, headroom):
    p = OUT / "plots"; p.mkdir(parents=True, exist_ok=True)
    for field, title, filename in (("unique_alpha", "Unique alpha strings", "unique_alpha_vs_shots.png"),
                                   ("unique_beta", "Unique beta strings", "unique_beta_vs_shots.png")):
        plt.figure(figsize=(8, 5))
        for name in WORKLOADS:
            subset = [r for r in discovery if r["workload"] == name and r["seed"] == 7]
            plt.plot([r["shots"] for r in subset], [r[field] for r in subset], label=name)
        plt.xscale("log"); plt.xlabel("Cumulative shots"); plt.ylabel(title); plt.legend(fontsize=7); plt.tight_layout(); plt.savefig(p / filename, dpi=150); plt.close()
    plt.figure(figsize=(8, 5))
    for row in eval_rows:
        if row.get("energy") is not None:
            plt.scatter(row["determinant_dimension"], abs(row.get("exact_error_ha") or row.get("approximate_discrepancy_ha") or 0) * 1000, alpha=.35)
    plt.xscale("log"); plt.yscale("log"); plt.xlabel("Actual determinant dimension"); plt.ylabel("Reference error/discrepancy (mHa)"); plt.tight_layout(); plt.savefig(p / "energy_error_vs_dimension.png", dpi=150); plt.close()
    plt.figure(figsize=(8, 5))
    for run in runs:
        if run["policy"] == "baps":
            xs = [x["determinant_dimension"] for x in run["history"]]; ys = [x.get("energy") for x in run["history"]]
            if xs: plt.plot(xs, ys, marker="o", label=f"{run['workload']}:{run['seed']}")
    plt.xlabel("Determinant dimension"); plt.ylabel("Measured energy (Ha)"); plt.legend(fontsize=6); plt.tight_layout(); plt.savefig(p / "measured_vs_predicted_curves.png", dpi=150); plt.close()
    profile = json.loads((OUT / "raw" / "processor_profile.json").read_text())
    plt.figure(figsize=(8, 5))
    for name in WORKLOADS:
        subset = [r for r in profile if r.get("workload") == name and r.get("solver_seconds") is not None]
        if subset: plt.plot([r["determinant_dimension"] for r in subset], [r["worker_wall_seconds"] for r in subset], "o-", label=name)
    plt.xscale("log"); plt.yscale("log"); plt.xlabel("Determinant dimension"); plt.ylabel("Worker wall time (s)"); plt.legend(); plt.tight_layout(); plt.savefig(p / "classical_time_vs_dimension.png", dpi=150); plt.close()
    overhead = [(r["worker_wall_seconds"] - r["solver_seconds"], r["solver_seconds"]) for r in profile if r.get("solver_seconds") and r.get("worker_wall_seconds")]
    if overhead:
        plt.figure(figsize=(7, 5)); plt.scatter([x[1] for x in overhead], [x[0] for x in overhead]); plt.xlabel("Solver time (s)"); plt.ylabel("Worker overhead (s)"); plt.tight_layout(); plt.savefig(p / "worker_overhead_vs_solver.png", dpi=150); plt.close()
    plt.figure(figsize=(8, 5)); vals = [r["one_shot_headroom"] * 100 for r in headroom if r.get("one_shot_headroom") is not None]; vals2 = [r["nested_headroom"] * 100 for r in headroom if r.get("nested_headroom") is not None]; plt.boxplot([vals or [0], vals2 or [0]], tick_labels=["One-shot", "Nested"]); plt.ylabel("Headroom over fixed (%)"); plt.tight_layout(); plt.savefig(p / "oracle_headroom.png", dpi=150); plt.close()
    # Policy termination and resource comparisons.
    summaries = []
    for run in runs:
        refrow = ref(run["workload"]); last = run["history"][-1] if run["history"] else {}
        hit = first_target(run["history"], refrow)
        summaries.append({"workload": run["workload"], "seed": run["seed"], "policy": run["policy"], "termination_seconds": completion(hit or last) if last else None, "shots": last.get("cumulative_shots"), "processors": last.get("processors", 1), "target_attained": hit is not None})
    (OUT / "processed" / "policy_summary.json").write_text(json.dumps(summaries, indent=2, allow_nan=False))
    for field, filename, ylabel in (("termination_seconds", "policy_termination_time.png", "Target termination time (s)"), ("shots", "processor_seconds_and_samples.png", "Requested samples")):
        plt.figure(figsize=(9, 5)); data = {policy: [x[field] for x in summaries if x["policy"] == policy and x[field] is not None] for policy in ("fixed", "geometric", "baps")}; plt.boxplot(list(data.values()), tick_labels=list(data)); plt.ylabel(ylabel); plt.tight_layout(); plt.savefig(p / filename, dpi=150); plt.close()
    plt.figure(figsize=(8, 5));
    for cost in QUANTUM_COSTS:
        means = []
        for policy in ("fixed", "geometric", "baps"):
            values = []
            for run in runs:
                if run["policy"] == policy and run["history"]:
                    values.append(completion(run["history"][-1], cost))
            means.append(statistics.mean(values) if values else 0)
        plt.plot(["fixed", "geometric", "baps"], means, marker="o", label=f"{cost*1e6:g} µs")
    plt.ylabel("Modeled completion time (s)"); plt.legend(); plt.tight_layout(); plt.savefig(p / "quantum_cost_scenarios.png", dpi=150); plt.close()


def main():
    discovery = json.loads((OUT / "raw" / "discovery_curves.json").read_text())
    runs, eval_rows = evaluate_policy_runs()
    headroom = oracle_headroom(runs); scheduler = scheduler_replay(runs)
    plots(discovery, runs, eval_rows, headroom)
    exact = [r for r in eval_rows if r["reference_exact"]]
    target = [r for r in exact if r.get("exact_error_ha") is not None and r["exact_error_ha"] <= THRESHOLD]
    report = {
        "workloads": list(WORKLOADS), "seeds": list(SEEDS),
        "exact_target_attainment": len(target) / len(exact) if exact else 0,
        "oracle_headroom_mean_one_shot": statistics.mean([r["one_shot_headroom"] for r in headroom if r.get("one_shot_headroom") is not None]) if any(r.get("one_shot_headroom") is not None for r in headroom) else None,
        "oracle_headroom_mean_nested": statistics.mean([r["nested_headroom"] for r in headroom if r.get("nested_headroom") is not None]) if any(r.get("nested_headroom") is not None for r in headroom) else None,
        "scheduler_replay": scheduler,
        "cache_entries": len(json.loads((OUT / "raw" / "energy_cache.json").read_text())),
    }
    (OUT / "processed" / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    return report


if __name__ == "__main__":
    main()
