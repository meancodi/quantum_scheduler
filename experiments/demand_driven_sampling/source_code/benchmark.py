"""Held-out DDS comparison benchmark with resumable raw checkpoints."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import statistics
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .baselines import (
    CPUAdaptiveFixedSamplingRunner,
    FixedAllocation,
    StageBalancedAllocationRunner,
    TunedFixedAllocationRunner,
)
from .literature_baselines import (
    IBMWorkflowInspiredRunner,
    PolluxInspiredRunner,
    QonductorInspiredRunner,
)
from .prepare_workload_suite import CHECKPOINTS, OUT
from .run_integration import load_profile, variants as legacy_variants
from .shared.config import DDSConfig
from .shared.resources import calculate_resources
from .shared.runner import DDSRunner
from .shared.sampling import SampleProvider
from .shared.worker_adapter import WorkerAdapter


ALL_SEEDS = (7, 11, 19, 23, 31)
QUANTUM_COSTS = (1e-6, 10e-6, 100e-6)
SUBMISSION_OVERHEAD = 0.02
ACCURACY_THRESHOLDS_HA = (0.0016, 0.005, 0.010, 0.025, 0.050)
STRATEGIES = (
    "tuned_fixed_allocation", "stage_balanced_allocation",
    "cpu_adaptive_fixed_sampling", "dds_basic", "dds_sampling",
    "dds_batch", "dds_full", "qonductor_inspired_allocation",
    "ibm_sqd_workflow_inspired", "pollux_progress_inspired",
)
ALL_HELDOUT = (
    "hf_sto", "hf_stretched_sto", "nh3_sto", "ch4_sto", "n2_sto",
    "n2_stretched_sto", "co2_sto", "c2h2_sto", "c2h4_sto", "h12_sto",
    "h14_sto", "hf_631", "nh3_631", "ch4_631", "n2_631", "co2_631",
    "c2h2_631", "c2h4_631",
)


def _configured_names(variable, default):
    value = os.environ.get(variable)
    if not value:
        return tuple(default)
    return tuple(item.strip() for item in value.split(",") if item.strip())


SEEDS = tuple(int(item) for item in _configured_names(
    "DDS_BENCHMARK_SEEDS", ALL_SEEDS
))
HELDOUT = _configured_names("DDS_BENCHMARK_WORKLOADS", ALL_HELDOUT)
RUN_SENSITIVITY = os.environ.get(
    "DDS_BENCHMARK_RUN_SENSITIVITY", "1"
) not in {"0", "false", "False"}

ROOT = Path(__file__).resolve().parents[3]
WORKER_SOURCE = ROOT / "experiments" / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
BENCH = Path(os.environ.get(
    "DDS_BENCHMARK_ROOT", str(OUT / "raw" / "benchmark")
))
RUNS = BENCH / "runs"
PROGRESS_PATH = BENCH / "PROGRESS.md"
POLICY_PATH = OUT / "raw" / "frozen_policy.json"
MANIFEST_PATH = OUT / "reports" / "DDS_WORKLOAD_MANIFEST.json"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def policy_and_manifest():
    policy = json.loads(POLICY_PATH.read_text())
    manifest = json.loads(MANIFEST_PATH.read_text())
    heldout = [row for row in manifest["workloads"] if row["split"] == "held_out"]
    names = tuple(row["name"] for row in heldout)
    if not set(HELDOUT).issubset(names):
        raise RuntimeError(f"requested workload missing from manifest: {HELDOUT}")
    return policy, manifest, {
        "policy_hash": sha256(POLICY_PATH),
        "worker_source_hash": sha256(WORKER_SOURCE),
        "manifest_hash": sha256(MANIFEST_PATH),
    }


def cache_for(name):
    cache = OUT / "raw" / "preparation_suite" / "checkpoints" / name
    if not (cache / "runtime.npz").exists():
        raise FileNotFoundError(f"missing prepared workload cache: {cache}")
    return cache


def dds_config(policy, *, alpha):
    values = dict(policy["all_dds_parameters"])
    values["alpha"] = float(alpha)
    if isinstance(values.get("cpu_choices"), list):
        values["cpu_choices"] = tuple(values["cpu_choices"])
    return DDSConfig(**values)


def allocation(policy, scenario):
    if scenario == "primary_10us":
        row = policy["stage_balanced_scenarios"]["1e-05"]["selected"]
    else:
        key = {"sensitivity_1us": "1e-06", "sensitivity_100us": "0.0001"}[scenario]
        row = policy["stage_balanced_scenarios"][key]["selected"]
    return FixedAllocation(int(row["shots"]), int(row["batch"]), int(row["processors"]))


def base_identity(name, seed, strategy, scenario, hashes):
    return {
        "workload": name, "seed": int(seed), "strategy": strategy,
        "scenario": scenario, "policy_hash": hashes["policy_hash"],
        "worker_source_hash": hashes["worker_source_hash"],
        "manifest_hash": hashes["manifest_hash"],
    }


def add_resource_snapshots(history, runner, quantum_cost):
    for row in history:
        snapshot = row.setdefault("cumulative_resource_snapshot", {})
        shots = int(row.get("cumulative_shots", 0))
        submissions = int(snapshot.get("quantum_submissions", 0))
        quantum = shots * quantum_cost + submissions * SUBMISSION_OVERHEAD
        worker = float(row.get("cumulative_worker_wall_seconds", 0.0) or 0.0)
        selection = float(snapshot.get("selection_seconds", 0.0) or 0.0)
        ingestion = float(snapshot.get("sample_ingestion_seconds", 0.0) or 0.0)
        controller = float(snapshot.get("controller_seconds", 0.0) or 0.0)
        other = float(getattr(runner, "other_execution_seconds", 0.0) or 0.0)
        snapshot.update({
            "modeled_quantum_seconds": quantum,
            "other_nonoverlapping_seconds": other,
            "modeled_completion_seconds": (
                quantum + worker + selection + ingestion + controller + other
            ),
            "worker_processor_seconds": row.get("cumulative_worker_processor_seconds"),
            "worker_processor_hours": (
                float(row.get("cumulative_worker_processor_seconds", 0.0) or 0.0) / 3600.0
            ),
        })
        row["quantum_time_per_shot"] = quantum_cost
        row["submission_overhead_seconds"] = SUBMISSION_OVERHEAD


def evaluate_reference(history, evaluation):
    reference = float(evaluation["energy"])
    exact = bool(evaluation.get("exact_within_basis", False))
    key = "exact_reference_error_ha" if exact else "approximate_reference_discrepancy_ha"
    for row in history:
        row[key] = (
            abs(float(row["energy"]) - reference)
            if row.get("converged") and row.get("energy") is not None else None
        )
    thresholds = {}
    for threshold in ACCURACY_THRESHOLDS_HA:
        hit = next((row for row in history if row.get("converged") and
                    row.get(key) is not None and row[key] <= threshold), None)
        thresholds[str(threshold)] = {
            "status": "successful" if hit else "censored",
            "iteration": hit.get("iteration") if hit else None,
            "cumulative_resource_snapshot": (
                hit.get("cumulative_resource_snapshot") if hit else None
            ),
        }
    return {
        "reference_energy": reference,
        "reference_method": evaluation.get("method"),
        "reference_exact": exact,
        "error_field": key,
        "thresholds": thresholds,
        "final_converged_error_ha": next((row[key] for row in reversed(history)
                                           if row.get("converged") and row.get(key) is not None), None),
    }


def actual_run(name, seed, strategy, scenario, policy, hashes, profile):
    cache = cache_for(name)
    stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    na, nb = map(int, runtime["nelec"])
    theoretical = math.comb(n, na) * math.comb(n, nb)
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    config = dds_config(policy, alpha=policy["dds"]["alpha"])
    run_tag = f"benchmark_v1_{scenario}_{strategy}_{name}_{seed}_{hashes['policy_hash'][:12]}"
    if strategy == "tuned_fixed_allocation":
        chosen = policy["fixed_allocation"]
        alloc = FixedAllocation(int(chosen["shots"]), int(chosen["batch"]), int(chosen["processors"]))
        config = replace(config, max_shots=alloc.shots)
        worker = WorkerAdapter(cache, BENCH / "numerical" / strategy, seed,
                               config.memory_limit_bytes, run_tag=run_tag)
        runner = TunedFixedAllocationRunner(
            SampleProvider(stream), worker, theoretical, config,
            is_valid=is_valid, cpu_profile=profile, allocation=alloc
        )
    elif strategy == "stage_balanced_allocation":
        alloc = allocation(policy, scenario)
        config = replace(config, max_shots=alloc.shots)
        worker = WorkerAdapter(cache, BENCH / "numerical" / strategy, seed,
                               config.memory_limit_bytes, run_tag=run_tag)
        runner = StageBalancedAllocationRunner(
            SampleProvider(stream), worker, theoretical, config,
            is_valid=is_valid, cpu_profile=profile, allocation=alloc
        )
    elif strategy == "cpu_adaptive_fixed_sampling":
        config = replace(config, max_shots=int(policy["cpu_adaptive_fixed_sampling"]["shots"]))
        worker = WorkerAdapter(cache, BENCH / "numerical" / strategy, seed,
                               config.memory_limit_bytes, run_tag=run_tag)
        runner = CPUAdaptiveFixedSamplingRunner(
            SampleProvider(stream), worker, theoretical, config,
            is_valid=is_valid, cpu_profile=profile
        )
    elif strategy in ("qonductor_inspired_allocation",
                      "ibm_sqd_workflow_inspired",
                      "pollux_progress_inspired"):
        config = replace(config, max_shots=int(policy["all_dds_parameters"]["max_shots"]))
        worker = WorkerAdapter(cache, BENCH / "numerical" / strategy, seed,
                               config.memory_limit_bytes, run_tag=run_tag)
        runner_type = {
            "qonductor_inspired_allocation": QonductorInspiredRunner,
            "ibm_sqd_workflow_inspired": IBMWorkflowInspiredRunner,
            "pollux_progress_inspired": PolluxInspiredRunner,
        }[strategy]
        runner = runner_type(
            SampleProvider(stream), worker, theoretical, config,
            is_valid=is_valid, cpu_profile=profile,
            available_processors=16,
        )
    else:
        flags = {
            "dds_basic": (False, False, False),
            "dds_sampling": (True, False, False),
            "dds_batch": (True, True, False),
            "dds_full": (True, True, True),
        }[strategy]
        config = replace(config, adaptive_sampling=flags[0],
                         adaptive_batch=flags[1], adaptive_cpu=flags[2])
        worker = WorkerAdapter(cache, BENCH / "numerical" / strategy, seed,
                               config.memory_limit_bytes, run_tag=run_tag)
        runner = DDSRunner(
            SampleProvider(stream), worker, theoretical, config,
            cpu_profile=profile, available_processors=16, is_valid=is_valid
        )
    started = time.perf_counter()
    state = runner.run()
    elapsed = time.perf_counter() - started
    evaluation = json.loads((cache / "evaluation.json").read_text())
    history = state.history
    add_resource_snapshots(history, runner, 10e-6)
    resources = calculate_resources(
        state, runner.pool.total_shots, 10e-6, SUBMISSION_OVERHEAD,
        runner.selection_seconds, runner.controller_seconds,
        sample_ingestion_seconds=runner.sample_ingestion_seconds,
        other_execution_seconds=runner.other_execution_seconds,
    )
    resources["measured_execution_seconds"] = elapsed
    resources["timing_status"] = "measured_worker_and_controller"
    reference = evaluate_reference(history, evaluation)
    execution_status = "failed" if any(row.get("status") != "completed" for row in history) else "completed"
    return {
        "identity": base_identity(name, seed, strategy, scenario, hashes),
        "execution_status": execution_status,
        "numerical_execution": "fresh_numerical_subprocesses",
        "history": history, "events": runner.events,
        "resources": resources,
        "termination_reason": state.termination_reason,
        "reference_evaluation": reference,
        "elapsed_wall_seconds": elapsed,
    }


def replay_record(source, scenario, policy, hashes):
    identity = dict(source["identity"])
    identity["scenario"] = scenario
    cost = {"sensitivity_1us": 1e-6, "primary_10us": 10e-6,
            "sensitivity_100us": 100e-6}[scenario]
    history = json.loads(json.dumps(source["history"]))
    for row in history:
        add_resource_snapshots([row], _ReplayRunner(), cost)
    resources = dict(source["resources"])
    resources["modeled_quantum_seconds"] = (
        resources["requested_shots"] * cost
        + resources["quantum_submissions"] * SUBMISSION_OVERHEAD
    )
    resources["modeled_completion_seconds"] = (
        resources["modeled_quantum_seconds"]
        + resources["total_worker_wall_seconds"]
        + resources["selection_seconds"]
        + resources["sample_ingestion_seconds"]
        + resources["controller_seconds"]
        + resources.get("other_execution_seconds", 0.0)
    )
    return {
        "identity": identity,
        "execution_status": source["execution_status"],
        "numerical_execution": "reused_numerical_trace_modeled_sensitivity",
        "history": history, "events": source["events"],
        "resources": resources,
        "termination_reason": source["termination_reason"],
        "reference_evaluation": source["reference_evaluation"],
        "reused_from_run": source["identity"],
    }


class _ReplayRunner:
    other_execution_seconds = 0.0


def run_path(identity):
    token = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]
    return RUNS / f"{token}.json"


def load_completed(identity):
    path = run_path(identity)
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text())
    except json.JSONDecodeError:
        return None
    if value.get("identity") == identity and value.get("execution_status") == "completed":
        return value
    return None


def checkpoint(identity, record):
    path = run_path(identity)
    atomic_json(path, record)


def progress(primary_records, started, current=""):
    complete = len(primary_records)
    actual = sum(r.get("numerical_execution") == "fresh_numerical_subprocesses"
                 for r in primary_records)
    failed = sum(r.get("execution_status") == "failed" for r in primary_records)
    elapsed = time.perf_counter() - started
    rate = elapsed / complete if complete else 0.0
    expected = len(HELDOUT) * len(SEEDS) * len(STRATEGIES)
    remaining = max(0, expected - complete)
    print(json.dumps({"event": "benchmark_progress", "completed_primary_runs": complete,
                      "primary_total": expected, "actual_numerical_runs": actual,
                      "failed_runs": failed, "current": current,
                      "elapsed_wall_seconds": elapsed,
                      "estimated_remaining_seconds": remaining * rate}), flush=True)
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_PATH.write_text(
        "# Held-out DDS benchmark progress\n\n"
        f"- Completed primary runs: {complete} / {expected}\n"
        f"- Actual numerical executions: {actual}\n"
        f"- Failed primary runs: {failed}\n"
        f"- Current workload/strategy: {current}\n"
        f"- Elapsed wall time (s): {elapsed:.3f}\n"
        f"- Estimated remaining time (s): {remaining * rate:.3f}\n"
        "- Peak memory is retained per run in the raw history/resource records.\n"
    )


def load_primary_records(hashes):
    records = []
    for path in sorted(RUNS.glob("*.json")):
        try:
            row = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        identity = row.get("identity", {})
        if (identity.get("scenario") == "primary_10us"
                and all(identity.get(k) == v for k, v in hashes.items())):
            records.append(row)
    return records


def consolidate(records):
    rows = []
    for record in records:
        identity = record["identity"]
        ref = record["reference_evaluation"]
        for threshold, result in ref["thresholds"].items():
            rows.append({
                **identity, "execution_status": record["execution_status"],
                "numerical_execution": record["numerical_execution"],
                "termination_reason": record["termination_reason"],
                "reference_method": ref["reference_method"],
                "reference_exact": ref["reference_exact"],
                "accuracy_threshold_ha": float(threshold),
                "threshold_status": result["status"],
                "threshold_iteration": result["iteration"],
                "threshold_completion_seconds": (
                    result["cumulative_resource_snapshot"].get("modeled_completion_seconds")
                    if result["cumulative_resource_snapshot"] else None
                ),
                "requested_shots": record["resources"]["requested_shots"],
                "modeled_completion_seconds": record["resources"]["modeled_completion_seconds"],
                "allocated_processor_hours": record["resources"]["allocated_processor_hours"],
                "peak_memory_bytes": record["resources"]["peak_memory_bytes"],
                "final_error_ha": ref["final_converged_error_ha"],
            })
    return rows


def write_outputs(records, policy, hashes):
    report_dir = BENCH / "reports"
    image_dir = BENCH / "plots"
    report_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)
    all_rows = consolidate(records)
    atomic_json(BENCH / "benchmark_manifest.json", {
        "primary_runs": len(HELDOUT) * len(SEEDS) * len(STRATEGIES), "heldout_workloads": list(HELDOUT),
        "seeds": list(SEEDS), "strategies": list(STRATEGIES),
        "quantum_costs": list(QUANTUM_COSTS),
        "submission_overhead_seconds": SUBMISSION_OVERHEAD,
        "accuracy_thresholds_ha": list(ACCURACY_THRESHOLDS_HA),
        "hashes": hashes, "policy_snapshot": policy,
    })
    atomic_json(BENCH / "consolidated.json", all_rows)
    iterations = []
    for record in records:
        for history in record.get("history", []):
            iterations.append({
                **record["identity"],
                "execution_status": record["execution_status"],
                "numerical_execution": record["numerical_execution"],
                "termination_reason": record["termination_reason"],
                **history,
            })
    atomic_json(BENCH / "per_iteration.json", iterations)
    if iterations:
        fields = []
        seen = set()
        for row in iterations:
            for field in row:
                if field not in seen:
                    seen.add(field); fields.append(field)
        with (BENCH / "per_iteration.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader(); writer.writerows(iterations)
    if all_rows:
        with (BENCH / "consolidated.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(all_rows[0]))
            writer.writeheader(); writer.writerows(all_rows)
    atomic_json(report_dir / "benchmark_completeness.json", {
        "primary_completed": sum(r["identity"]["scenario"] == "primary_10us" for r in records),
        "primary_expected": len(HELDOUT) * len(SEEDS) * len(STRATEGIES), "all_record_count": len(records),
        "failed_records": sum(r["execution_status"] == "failed" for r in records),
        "actual_numerical_solves": sum(
            sum(h.get("status") == "completed" for h in r.get("history", []))
            for r in records if r["numerical_execution"] == "fresh_numerical_subprocesses"
        ),
    })
    write_figures(records, all_rows, image_dir)
    failed = [r for r in records if r["execution_status"] == "failed"]
    atomic_json(report_dir / "FAILURES_AND_INCOMPLETE.json", failed)
    (report_dir / "BENCHMARK_EXECUTION.md").write_text(
        "# Held-out DDS benchmark\n\n"
        f"Primary completion: {sum(r['identity']['scenario'] == 'primary_10us' for r in records)} / {len(HELDOUT) * len(SEEDS) * len(STRATEGIES)}.\n"
        f"All stored records including sensitivity: {len(records)}.\n"
        f"Failed/incomplete records: {len(failed)}.\n\n"
        "Development workloads were excluded from primary aggregates. Approximate CCSD(T) discrepancies are reported separately from exact FCI errors. Sensitivity replays are labeled and do not claim fresh numerical execution.\n"
    )


def write_figures(records, rows, directory):
    if not rows:
        return
    primary = [r for r in rows if r["scenario"] == "primary_10us"]
    def grouped(field, threshold=None):
        values = {}
        for row in primary:
            if threshold is not None and row["accuracy_threshold_ha"] != threshold:
                continue
            if row["reference_exact"] is not True:
                continue
            values.setdefault(row["strategy"], []).append(row[field])
        return values
    for filename, field, ylabel in (
        ("requested_shots_by_strategy.png", "requested_shots", "Requested shots"),
        ("modeled_completion_time_by_strategy.png", "modeled_completion_seconds", "Modeled completion time (s)"),
        ("allocated_processor_hours_by_strategy.png", "allocated_processor_hours", "Allocated processor-hours"),
        ("peak_memory_by_strategy.png", "peak_memory_bytes", "Peak memory (bytes)"),
    ):
        data = grouped(field)
        plt.figure(figsize=(10, 5)); plt.boxplot([v for v in data.values()], tick_labels=list(data))
        plt.ylabel(ylabel); plt.xticks(rotation=30, ha="right"); plt.tight_layout(); plt.savefig(directory / filename, dpi=150); plt.close()
    success = {}
    for threshold in ACCURACY_THRESHOLDS_HA:
        data = grouped("threshold_status", threshold)
        success[str(threshold)] = {key: sum(value == "successful" for value in vals) / len(vals)
                                   for key, vals in data.items()}
    plt.figure(figsize=(10, 5))
    for strategy in STRATEGIES:
        plt.plot(list(success), [success[t].get(strategy, 0) for t in success], marker="o", label=strategy)
    plt.ylabel("Exact-reference success rate"); plt.xlabel("Threshold (Ha)"); plt.legend(fontsize=7); plt.tight_layout(); plt.savefig(directory / "accuracy_success_rate_by_strategy.png", dpi=150); plt.close()
    exact = [r for r in primary if r["reference_exact"] and r["accuracy_threshold_ha"] == .0016 and r["final_error_ha"] is not None]
    plt.figure(figsize=(10, 5))
    for strategy in STRATEGIES:
        vals = [r["final_error_ha"] * 1000 for r in exact if r["strategy"] == strategy]
        if vals: plt.boxplot(vals, positions=[STRATEGIES.index(strategy) + 1], widths=.6)
    plt.xticks(range(1, len(STRATEGIES) + 1), STRATEGIES, rotation=30, ha="right"); plt.ylabel("Final exact error (mHa)"); plt.tight_layout(); plt.savefig(directory / "final_exact_error_distributions.png", dpi=150); plt.close()
    approx = [r for r in primary if not r["reference_exact"] and r["accuracy_threshold_ha"] == .0016 and r["final_error_ha"] is not None]
    plt.figure(figsize=(10, 5))
    for strategy in STRATEGIES:
        vals = [r["final_error_ha"] * 1000 for r in approx if r["strategy"] == strategy]
        if vals: plt.boxplot(vals, positions=[STRATEGIES.index(strategy) + 1], widths=.6)
    plt.xticks(range(1, len(STRATEGIES) + 1), STRATEGIES, rotation=30, ha="right"); plt.ylabel("Approximate-reference discrepancy (mHa)"); plt.tight_layout(); plt.savefig(directory / "approximate_reference_discrepancies.png", dpi=150); plt.close()
    for threshold, filename in ((.0016, "time_to_1_6_mha.png"), (.005, "time_to_5_mha.png")):
        data = {}
        for row in primary:
            if row["accuracy_threshold_ha"] == threshold and row["threshold_completion_seconds"] is not None:
                data.setdefault(row["strategy"], []).append(row["threshold_completion_seconds"])
        plt.figure(figsize=(10, 5)); plt.boxplot([data.get(s, []) or [float("nan")] for s in STRATEGIES], tick_labels=STRATEGIES)
        plt.ylabel("Completion time (s)"); plt.xticks(rotation=30, ha="right"); plt.tight_layout(); plt.savefig(directory / filename, dpi=150); plt.close()
    sensitivity = [r for r in rows if r["accuracy_threshold_ha"] == .0016]
    data = {}
    for row in sensitivity:
        data.setdefault((row["scenario"], row["strategy"]), []).append(row["modeled_completion_seconds"])
    plt.figure(figsize=(10, 5))
    for strategy in STRATEGIES:
        vals = [statistics.mean(data[(scenario, strategy)]) for scenario in ("sensitivity_1us", "primary_10us", "sensitivity_100us") if (scenario, strategy) in data]
        if vals: plt.plot((1, 10, 100)[:len(vals)], vals, marker="o", label=strategy)
    plt.xscale("log"); plt.xlabel("Quantum cost per shot (microseconds)"); plt.ylabel("Modeled completion time (s)"); plt.legend(fontsize=7); plt.tight_layout(); plt.savefig(directory / "quantum_cost_sensitivity.png", dpi=150); plt.close()
    # Individual DDS-Full trajectories are plotted from retained raw histories.
    dds_full = [r for r in records if r["identity"]["strategy"] == "dds_full"
                and r["identity"]["scenario"] == "primary_10us"]
    for xfield, filename, xlabel in (
        ("cumulative_shots", "dds_full_energy_vs_shots.png", "Cumulative shots"),
        ("modeled_completion_seconds", "dds_full_energy_vs_completion.png", "Cumulative completion time (s)"),
    ):
        plt.figure(figsize=(10, 6))
        for record in dds_full:
            history = record.get("history", [])
            xs = [h.get(xfield) if xfield != "modeled_completion_seconds"
                  else h.get("cumulative_resource_snapshot", {}).get(xfield)
                  for h in history]
            ys = [h.get("best_energy") for h in history]
            if xs and any(x is not None and y is not None for x, y in zip(xs, ys)):
                plt.plot(xs, ys, alpha=.25)
        plt.xlabel(xlabel); plt.ylabel("Best converged energy (Ha)"); plt.grid(True, alpha=.3)
        plt.tight_layout(); plt.savefig(directory / filename, dpi=150); plt.close()
    plt.figure(figsize=(10, 6))
    for record in dds_full:
        history = record.get("history", [])
        xs = [h.get("iteration") for h in history]
        ys = [h.get("processors") for h in history]
        if xs: plt.step(xs, ys, where="post", alpha=.25)
    plt.xlabel("Iteration"); plt.ylabel("Allocated processors"); plt.grid(True, alpha=.3)
    plt.tight_layout(); plt.savefig(directory / "cpu_allocation_trajectories.png", dpi=150); plt.close()
    plt.figure(figsize=(10, 6))
    for record in records:
        if record["identity"]["scenario"] != "primary_10us": continue
        history = record.get("history", [])
        xs = [h.get("cumulative_shots") for h in history]
        ys = [h.get("determinant_dimension") for h in history]
        if xs: plt.plot(xs, ys, alpha=.15)
    plt.xlabel("Cumulative shots"); plt.ylabel("Determinant dimension"); plt.yscale("log"); plt.grid(True, alpha=.3)
    plt.tight_layout(); plt.savefig(directory / "determinant_space_growth_trajectories.png", dpi=150); plt.close()
    counts = {}
    for record in records:
        if record["identity"]["scenario"] == "primary_10us":
            key = (record["identity"]["strategy"], record["termination_reason"])
            counts[key] = counts.get(key, 0) + 1
    plt.figure(figsize=(12, 5))
    labels = [f"{strategy}\n{reason}" for strategy, reason in counts]
    plt.bar(labels, list(counts.values())); plt.ylabel("Runs"); plt.xticks(rotation=60, ha="right")
    plt.tight_layout(); plt.savefig(directory / "termination_reason_distributions.png", dpi=150); plt.close()


def main():
    policy, manifest, hashes = policy_and_manifest()
    BENCH.mkdir(parents=True, exist_ok=True); RUNS.mkdir(parents=True, exist_ok=True)
    profile = load_profile()
    started = time.perf_counter()
    primary_records = load_primary_records(hashes)
    primary_keys = {(r["identity"]["workload"], r["identity"]["seed"], r["identity"]["strategy"]): r for r in primary_records}
    for name in HELDOUT:
        for seed in SEEDS:
            for strategy in STRATEGIES:
                identity = base_identity(name, seed, strategy, "primary_10us", hashes)
                record = load_completed(identity)
                if record is None:
                    record = actual_run(name, seed, strategy, "primary_10us", policy, hashes, profile)
                    checkpoint(identity, record)
                primary_keys[(name, seed, strategy)] = record
                primary_records = list(primary_keys.values())
                if len(primary_records) % 20 == 0 or len(primary_records) == 1:
                    progress(primary_records, started, f"{name}/{strategy}")
    records = list(primary_keys.values())
    if RUN_SENSITIVITY:
        # Sensitivity records reuse identical numerical traces except where the
        # frozen stage-balanced allocation changes and therefore requires a run.
        for scenario in ("sensitivity_1us", "sensitivity_100us"):
            for name in HELDOUT:
                for seed in SEEDS:
                    for strategy in STRATEGIES:
                        identity = base_identity(name, seed, strategy, scenario, hashes)
                        record = load_completed(identity)
                        if record is None:
                            source = primary_keys[(name, seed, strategy)]
                            if strategy == "stage_balanced_allocation":
                                record = actual_run(name, seed, strategy, scenario, policy, hashes, profile)
                            else:
                                record = replay_record(source, scenario, policy, hashes)
                            checkpoint(identity, record)
                        records.append(record)
    write_outputs(records, policy, hashes)
    progress(primary_records, started, "complete")


if __name__ == "__main__":
    main()
