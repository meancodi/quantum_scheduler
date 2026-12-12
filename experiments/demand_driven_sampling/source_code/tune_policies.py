"""Development-only tuning and freezing for the seven DDS comparisons."""
from __future__ import annotations

import json
import math
import statistics
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .prepare_workload_suite import CHECKPOINTS, OUT
from .shared.config import DDSConfig
from .shared.cpu_profile import choose_processors
from .shared.resources import calculate_resources
from .shared.runner import DDSRunner
from .shared.sampling import SampleProvider
from .shared.worker_adapter import CPUProfileTable, WorkerAdapter


DEV_NAMES = (
    "h2_sto", "lih_sto", "lih_stretched_sto", "beh2_sto", "h2o_sto",
    "co_sto", "co_stretched_sto", "h8_sto", "h10_sto", "h2o_631", "co_631",
)
SHOTS = (1000, 10000, 100000, 1000000)
BATCHES = (100, 500, 2000, 10000)
CPUS = (1, 2, 4, 8, 16)
ALPHAS = (1.0, 1.5, 2.0)
EXACT_THRESHOLDS = (0.0016, 0.005)


def load_rows():
    return json.loads((OUT / "reports" / "SQD_CLASSICAL_CHARACTERIZATION.json").read_text())


def load_profile():
    path = OUT / "raw" / "cpu_scaling" / "cpu_profile.json"
    payload = json.loads(path.read_text())
    return CPUProfileTable(profiles=payload["profiles"],
                           neighbor_count=payload.get("neighbor_count", 3)), hashlib(path)


def hashlib(path):
    import hashlib as _hashlib
    return _hashlib.sha256(Path(path).read_bytes()).hexdigest()


def metadata():
    result = {}
    for name in DEV_NAMES:
        runtime = np.load(CHECKPOINTS / name / "runtime.npz")
        result[name] = {"active_orbitals": int(runtime["norb"]),
                        "nelec": tuple(map(int, runtime["nelec"]))}
    return result


def candidate_records(rows, workload, shots, batch):
    return [r for r in rows if r.get("name") == workload
            and r.get("requested_shots") == shots
            and r.get("requested_batch") == batch
            and r.get("status") == "completed"
            and r.get("converged")
            and r.get("reference_error_ha") is not None]


def estimate_cpu_seconds(row, processors, profile, active_orbitals):
    value = profile.predict(int(row["determinant_dimension"]), processors,
                            active_orbitals=active_orbitals)
    if value is not None:
        return value
    if processors == 1:
        return float(row.get("solver_seconds") or 0.0)
    return None


def score_allocation(rows, profile, meta, shots, batch, processors,
                     quantum_time_per_shot):
    records = []
    for name in DEV_NAMES:
        records.extend(candidate_records(rows, name, shots, batch))
    if not records:
        return None
    threshold_stats = {}
    for threshold in EXACT_THRESHOLDS:
        threshold_stats[str(threshold)] = sum(
            float(r["reference_error_ha"]) <= threshold for r in records
        ) / len(records)
    times = []
    processor_hours = []
    for row in records:
        seconds = estimate_cpu_seconds(row, processors, profile,
                                       meta[row["name"]]["active_orbitals"])
        if seconds is not None:
            times.append(shots * quantum_time_per_shot + 0.02 + seconds)
            processor_hours.append(processors * seconds / 3600.0)
    return {
        "shots": shots, "batch": batch, "processors": processors,
        "coverage_records": len(records),
        "coverage_workloads": sorted({r["name"] for r in records}),
        "exact_success_rate_1_6_mha": threshold_stats["0.0016"],
        "exact_success_rate_5_mha": threshold_stats["0.005"],
        "accuracy_matched_completion_seconds": statistics.mean(times) if times else None,
        "allocated_processor_hours": statistics.mean(processor_hours) if processor_hours else None,
        "records": records,
    }


def choose_fixed(rows, profile, meta):
    scored = []
    for shots in SHOTS:
        for batch in BATCHES:
            for processors in CPUS:
                score = score_allocation(
                    rows, profile, meta, shots, batch, processors, 10e-6
                )
                if score is not None:
                    scored.append(score)
    eligible = [s for s in scored if s["coverage_records"] >= 4]
    if not eligible:
        eligible = scored
    selected = min(eligible, key=lambda s: (
        -s["exact_success_rate_1_6_mha"],
        -s["exact_success_rate_5_mha"],
        s["accuracy_matched_completion_seconds"] or float("inf"),
        s["allocated_processor_hours"] or float("inf"),
    ))
    return {"selected": selected, "candidates": scored,
            "eligibility_rule": "at least four development allocation records"}


def choose_stage(rows, profile, meta, fixed):
    scenarios = {}
    for time_per_shot in (1e-6, 10e-6, 100e-6):
        candidates = []
        for score in fixed["candidates"]:
            records = score["records"]
            eligible = [r for r in records
                        if float(r["reference_error_ha"]) <= EXACT_THRESHOLDS[0]]
            if not eligible:
                continue
            classical_values = [estimate_cpu_seconds(
                r, score["processors"], profile,
                meta[r["name"]]["active_orbitals"]
            ) for r in eligible]
            classical_values = [v for v in classical_values if v is not None]
            if not classical_values:
                continue
            classical = statistics.mean(classical_values)
            quantum = score["shots"] * time_per_shot + 0.02
            candidates.append({
                "shots": score["shots"], "batch": score["batch"],
                "processors": score["processors"],
                "eligible_records": len(eligible), "quantum_time": quantum,
                "classical_time": classical,
                "imbalance": abs(math.log(max(quantum, 1e-9)) -
                                  math.log(max(classical, 1e-9))),
                "completion_time": quantum + classical,
            })
        # Apply the same accuracy-first priorities before optimizing stage
        # balance. Success rates are computed over the records available for
        # each allocation; no held-out result is consulted.
        for candidate in candidates:
            matching = next(s for s in fixed["candidates"]
                            if s["shots"] == candidate["shots"]
                            and s["batch"] == candidate["batch"]
                            and s["processors"] == candidate["processors"])
            records = matching["records"]
            candidate["success_rate_1_6_mha"] = sum(
                float(r["reference_error_ha"]) <= EXACT_THRESHOLDS[0]
                for r in records
            ) / len(records)
            candidate["success_rate_5_mha"] = sum(
                float(r["reference_error_ha"]) <= EXACT_THRESHOLDS[1]
                for r in records
            ) / len(records)
        if candidates:
            best_16 = max(c["success_rate_1_6_mha"] for c in candidates)
            eligible = [c for c in candidates if c["success_rate_1_6_mha"] == best_16]
            best_5 = max(c["success_rate_5_mha"] for c in eligible)
            eligible = [c for c in eligible if c["success_rate_5_mha"] == best_5]
            selected = min(eligible, key=lambda c: (c["imbalance"], c["completion_time"]))
        else:
            selected = None
        scenarios[str(time_per_shot)] = {"selected": selected, "candidates": candidates}
    return scenarios


def run_dds_full(name, seed, alpha, profile):
    cache = CHECKPOINTS / name
    stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    na, nb = map(int, runtime["nelec"])
    theoretical = math.comb(n, na) * math.comb(n, nb)
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    config = replace(DDSConfig(), alpha=alpha)
    worker = WorkerAdapter(cache, OUT / "raw" / "tuning_dds_full", seed,
                           config.memory_limit_bytes,
                           run_tag=f"tuning_dds_full_alpha_{alpha}")
    runner = DDSRunner(SampleProvider(stream), worker, theoretical, config,
                       cpu_profile=profile, available_processors=16,
                       is_valid=is_valid)
    state = runner.run()
    evaluation = json.loads((cache / "evaluation.json").read_text())
    valid_energies = [r["energy"] for r in state.history if r.get("converged") and r.get("energy") is not None]
    best_error = min((abs(e - float(evaluation["energy"])) for e in valid_energies), default=None)
    return {
        "workload": name, "seed": seed, "alpha": alpha,
        "history": state.history, "events": runner.events,
        "termination_reason": state.termination_reason,
        "best_energy_error_ha": best_error,
        "resources": calculate_resources(
            state, runner.pool.total_shots, 10e-6, .02,
            runner.selection_seconds, runner.controller_seconds,
            sample_ingestion_seconds=runner.sample_ingestion_seconds,
            other_execution_seconds=runner.other_execution_seconds,
        ),
    }


def tune_dds(profile):
    path = OUT / "raw" / "policy_tuning_dds_full.json"
    existing = json.loads(path.read_text()) if path.exists() else []
    done = {(r["workload"], r["seed"], r["alpha"]) for r in existing}
    for alpha in ALPHAS:
        for seed in (7, 11):
            for name in DEV_NAMES:
                key = (name, seed, alpha)
                if key in done:
                    continue
                row = run_dds_full(name, seed, alpha, profile)
                existing.append(row)
                path.write_text(json.dumps(existing, indent=2, allow_nan=False))
                print(json.dumps({"event": "dds_tuning", "workload": name,
                                  "seed": seed, "alpha": alpha,
                                  "solves": len(row["history"]),
                                  "termination": row["termination_reason"]}), flush=True)
    return existing


def choose_alpha(rows):
    summary = []
    for alpha in ALPHAS:
        subset = [r for r in rows if r["alpha"] == alpha]
        errors = [r["best_energy_error_ha"] for r in subset if r["best_energy_error_ha"] is not None]
        summary.append({
            "alpha": alpha, "runs": len(subset),
            "success_rate_1_6_mha": sum(e <= .0016 for e in errors) / len(subset) if subset else 0.0,
            "success_rate_5_mha": sum(e <= .005 for e in errors) / len(subset) if subset else 0.0,
            "mean_completion_seconds": statistics.mean(
                r["resources"]["modeled_completion_seconds"] for r in subset
            ) if subset else None,
            "mean_allocated_processor_hours": statistics.mean(
                r["resources"]["allocated_processor_hours"] for r in subset
            ) if subset else None,
            "failures": sum(r["termination_reason"] == "solver_failure" for r in subset),
        })
    selected = min(summary, key=lambda s: (
        -s["success_rate_1_6_mha"], -s["success_rate_5_mha"],
        s["mean_completion_seconds"] or float("inf"),
        s["mean_allocated_processor_hours"] or float("inf"),
    ))
    return {"selected": selected, "sensitivity": summary}


def write_outputs(fixed, stage, alpha, profile_hash, dds_rows, meta):
    root = OUT / "raw"
    from dataclasses import asdict
    dds_parameters = asdict(DDSConfig())
    selected_fixed = {k: v for k, v in fixed["selected"].items() if k != "records"}
    worker_source = Path(__file__).resolve().parents[2] / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
    frozen = {
        "all_dds_parameters": dds_parameters,
        "fixed_allocation": selected_fixed,
        "stage_balanced_scenarios": stage,
        "cpu_adaptive_fixed_sampling": {
            "shots": fixed["selected"]["shots"], "initial_batch": 100,
            "batch_growth": 1.5, "cpu_profile_identity": profile_hash,
        },
        "dds": {"alpha": alpha["selected"]["alpha"],
                "alpha_choices_evaluated": list(ALPHAS),
                "all_variants_use_selected_alpha": True,
                "unchanged_parameters": "DDSConfig defaults except alpha"},
        "cpu_profile_identity": profile_hash,
        "development_workloads": list(DEV_NAMES),
        "development_seeds": [7, 11],
        "numerical_worker_version": {
            "protocol": "explicit_subspace_v1",
            "worker_source_hash": hashlib(worker_source),
        },
        "heldout_results_inspected": False,
    }
    (root / "frozen_policy.json").write_text(json.dumps(frozen, indent=2, allow_nan=False))
    summary = {"fixed_allocation": fixed, "stage_balanced": stage,
               "dds_alpha": alpha, "profile_identity": profile_hash,
               "development_workloads": list(DEV_NAMES),
               "development_seed_counts": {str(a): sum(1 for r in dds_rows if r["alpha"] == a) for a in ALPHAS},
               "failures": [r for r in dds_rows if r["termination_reason"] == "solver_failure"],
               "metadata": meta}
    (OUT / "reports" / "POLICY_TUNING_SUMMARY.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    (OUT / "reports" / "POLICY_TUNING_SUMMARY.md").write_text(
        "# DDS comparison policy tuning\n\n"
        f"Development workloads: {', '.join(DEV_NAMES)}; seeds: 7 and 11. Held-out workloads were not inspected.\n\n"
        f"Selected fixed allocation: {fixed['selected']['shots']} shots, batch {fixed['selected']['batch']}.\n\n"
        f"Selected DDS surplus factor: {alpha['selected']['alpha']}.\n\n"
        "The fixed and stage selections use exact-reference development characterization records only. Approximate references and held-out results were excluded.\n"
    )
    fig, ax = plt.subplots(figsize=(6, 4))
    xs = [s["alpha"] for s in alpha["sensitivity"]]
    ys = [1000 * s["mean_completion_seconds"] for s in alpha["sensitivity"]]
    ax.plot(xs, ys, marker="o")
    ax.set(xlabel="DDS surplus factor (alpha)", ylabel="Mean completion time (ms)")
    ax.grid(True, alpha=.3); fig.tight_layout()
    fig.savefig(OUT / "images" / "dds_surplus_factor_sensitivity.png", dpi=160)
    plt.close(fig)


def main():
    rows = load_rows()
    profile, profile_hash = load_profile()
    meta = metadata()
    fixed = choose_fixed(rows, profile, meta)
    stage = choose_stage(rows, profile, meta, fixed)
    dds_rows = tune_dds(profile)
    alpha = choose_alpha(dds_rows)
    write_outputs(fixed, stage, alpha, profile_hash, dds_rows, meta)
    print(json.dumps({"fixed": fixed["selected"], "alpha": alpha["selected"],
                      "dds_runs": len(dds_rows)}))


if __name__ == "__main__":
    main()
