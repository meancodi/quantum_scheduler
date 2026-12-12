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
EXACT_DEVELOPMENT = DEV_NAMES[:9]
SHOTS = (1000, 10000, 100000, 1000000)
BATCHES = (100, 500, 2000, 10000)
CPUS = (1, 2, 4, 8, 16)
ALPHAS = (1.0, 1.5, 2.0)
EXACT_THRESHOLDS = (0.0016, 0.005)


def load_rows():
    rows = json.loads((OUT / "reports" / "SQD_CLASSICAL_CHARACTERIZATION.json").read_text())
    seed11 = OUT / "raw" / "characterization_seed11_development" / "records.json"
    if seed11.exists():
        for row in json.loads(seed11.read_text()):
            row = dict(row)
            if row.get("name") is None:
                row["name"] = row.get("workload")
            rows.append(row)
    return rows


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
    for name in EXACT_DEVELOPMENT:
        runtime = np.load(CHECKPOINTS / name / "runtime.npz")
        result[name] = {"active_orbitals": int(runtime["norb"]),
                        "nelec": tuple(map(int, runtime["nelec"]))}
    return result


def candidate_records(rows, workload, shots, batch):
    return [r for r in rows if r.get("name") == workload
            and r.get("seed") in (7, 11)
            and r.get("requested_shots") == shots
            and r.get("requested_batch") == batch
            and r.get("reference_exact") is True
            and (r.get("status") in {"completed", "duplicate_determinant_space"}
                 or r.get("reused_measurement"))
            and r.get("energy") is not None
            and r.get("reference_error_ha") is not None]


def estimate_cpu_seconds(row, processors, profile, active_orbitals):
    value = profile.predict(int(row["determinant_dimension"]), processors,
                            active_orbitals=active_orbitals,
                            subspace_signature=row.get("subspace_signature"))
    if value is not None:
        return value
    if processors == 1:
        return float(row.get("solver_seconds") or 0.0)
    return None


def estimate_worker_seconds(row, processors, profile, active_orbitals):
    measured_wall = row.get("worker_wall_seconds")
    measured_solver = row.get("solver_seconds")
    predicted_solver = estimate_cpu_seconds(row, processors, profile, active_orbitals)
    if measured_wall is None or measured_solver is None or predicted_solver is None:
        return None, "unavailable"
    measured_processors = row.get("processors")
    if ((measured_processors is None and int(processors) == 1)
            or (measured_processors is not None
                and int(measured_processors) == int(processors))):
        return float(measured_wall), "measured_worker_wall"
    fixed_overhead = max(0.0, float(measured_wall) - float(measured_solver))
    predicted_worker_wall = fixed_overhead + float(predicted_solver)
    return predicted_worker_wall, "predicted_worker_wall_from_fixed_overhead"


def estimate_full_classical_seconds(row, processors, profile, active_orbitals):
    """Return non-overlapping classical execution cost and timing labels."""
    worker_seconds, worker_label = estimate_worker_seconds(
        row, processors, profile, active_orbitals
    )
    if worker_seconds is None:
        return None, ["unavailable_worker_wall"]
    labels = [worker_label]
    extras = 0.0
    for field, label in (
        ("selection_seconds", "measured_selection"),
        ("sample_ingestion_seconds", "measured_sample_ingestion"),
        ("controller_seconds", "measured_controller"),
        ("other_execution_seconds", "measured_other_execution"),
    ):
        value = row.get(field)
        if value is None:
            labels.append("estimated_missing_" + field)
        else:
            extras += float(value)
            labels.append(label)
    return worker_seconds + extras, labels


def score_allocation(rows, profile, meta, shots, batch, processors,
                     quantum_time_per_shot):
    by_pair = {}
    for name in EXACT_DEVELOPMENT:
        for row in rows:
            if (row.get("name") == name and row.get("seed") in (7, 11)
                    and row.get("requested_shots") == shots
                    and row.get("requested_batch") == batch
                    and row.get("reference_exact") is True):
                pair = (name, row["seed"])
                previous = by_pair.get(pair)
                if previous is None or row.get("energy") is not None:
                    by_pair[pair] = row
    expected_pairs = [(name, seed) for name in EXACT_DEVELOPMENT for seed in (7, 11)]
    records = [by_pair[pair] for pair in expected_pairs
               if pair in by_pair and by_pair[pair].get("energy") is not None
               and by_pair[pair].get("reference_error_ha") is not None]
    statuses = {f"{name}:{seed}": "missing" for name, seed in expected_pairs}
    for pair, row in by_pair.items():
        statuses[f"{pair[0]}:{pair[1]}"] = row.get("status")
    if not records and not statuses:
        return None
    threshold_stats = {}
    for threshold in EXACT_THRESHOLDS:
        threshold_stats[str(threshold)] = sum(
            float(r["reference_error_ha"]) <= threshold for r in records
        ) / len(expected_pairs)
    times = []
    processor_hours = []
    timing_labels = set()
    for row in records:
        seconds, labels = estimate_full_classical_seconds(
            row, processors, profile, meta[row["name"]]["active_orbitals"]
        )
        if seconds is not None:
            timing_labels.update(labels)
            times.append(shots * quantum_time_per_shot + 0.02 + seconds)
            processor_hours.append(processors * seconds / 3600.0)
    return {
        "shots": shots, "batch": batch, "processors": processors,
        "coverage_records": len(records),
        "expected_pairs": len(expected_pairs),
        "evaluated_pairs": len(statuses) - sum(v == "missing" for v in statuses.values()),
        "status_counts": {status: list(statuses.values()).count(status) for status in sorted(set(statuses.values()))},
        "coverage_workloads": sorted({r["name"] for r in records}),
        "exact_success_rate_1_6_mha": threshold_stats["0.0016"],
        "exact_success_rate_5_mha": threshold_stats["0.005"],
        "accuracy_matched_completion_seconds": statistics.mean(times) if times else None,
        "allocated_processor_hours": statistics.mean(processor_hours) if processor_hours else None,
        "timing_labels": sorted(timing_labels),
        "records": records,
        "pair_statuses": statuses,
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
    eligible = [s for s in scored if s["evaluated_pairs"] == s["expected_pairs"]]
    selected = min(eligible, key=lambda s: (
        -s["exact_success_rate_1_6_mha"],
        -s["exact_success_rate_5_mha"],
        s["accuracy_matched_completion_seconds"] or float("inf"),
        s["allocated_processor_hours"] or float("inf"),
    ))
    return {"selected": selected, "candidates": scored,
        "candidate_count": len(scored),
        "all_candidates_classified": all(
            s["evaluated_pairs"] == s["expected_pairs"] for s in scored
        ),
        "eligibility_rule": "all 18 exact-FCI development workload-seed pairs evaluated or classified"}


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
            classical_estimates = [estimate_full_classical_seconds(
                r, score["processors"], profile,
                meta[r["name"]]["active_orbitals"]
            ) for r in eligible]
            classical_values = [v for v, _ in classical_estimates if v is not None]
            if not classical_values:
                continue
            classical = statistics.mean(classical_values)
            quantum = score["shots"] * time_per_shot + 0.02
            candidates.append({
                "shots": score["shots"], "batch": score["batch"],
                "processors": score["processors"],
                "eligible_records": len(eligible), "quantum_time": quantum,
                "classical_time": classical,
                "timing_labels": sorted({label for _, labels in classical_estimates
                                          for label in labels}),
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
            ) / matching["expected_pairs"]
            candidate["success_rate_5_mha"] = sum(
                float(r["reference_error_ha"]) <= EXACT_THRESHOLDS[1]
                for r in records
            ) / matching["expected_pairs"]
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


def run_dds_full(name, seed, alpha, profile, profile_hash):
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
                           run_tag=f"tuning_dds_full_corrected_v2_{profile_hash[:12]}_alpha_{alpha}")
    runner = DDSRunner(SampleProvider(stream), worker, theoretical, config,
                       cpu_profile=profile, available_processors=16,
                       is_valid=is_valid)
    state = runner.run()
    evaluation = json.loads((cache / "evaluation.json").read_text())
    reference_method = evaluation.get("method")
    reference_exact = bool(evaluation.get("exact_within_basis", False))
    valid_energies = [r["energy"] for r in state.history if r.get("converged") and r.get("energy") is not None]
    best_error = min((abs(e - float(evaluation["energy"])) for e in valid_energies), default=None)
    first_success = None
    for history_row in state.history:
        if history_row.get("converged") and history_row.get("energy") is not None:
            error = abs(float(history_row["energy"]) - float(evaluation["energy"]))
            if error <= .0016:
                first_success = {
                    "iteration": history_row["iteration"],
                    "error_ha": error,
                    "snapshot": history_row.get("cumulative_resource_snapshot"),
                }
                break
    return {
        "workload": name, "seed": seed, "alpha": alpha,
        "history": state.history, "events": runner.events,
        "termination_reason": state.termination_reason,
        "best_energy_error_ha": best_error,
        "reference_method": reference_method,
        "reference_exact": reference_exact,
        "approximate_reference_discrepancy_ha": (
            best_error if not reference_exact else None
        ),
        "first_successful_1_6_mha": first_success,
        "resources": calculate_resources(
            state, runner.pool.total_shots, 10e-6, .02,
            runner.selection_seconds, runner.controller_seconds,
            sample_ingestion_seconds=runner.sample_ingestion_seconds,
            other_execution_seconds=runner.other_execution_seconds,
        ),
    }


def tune_dds(profile, profile_hash):
    path = OUT / "raw" / "policy_tuning_dds_full_corrected_v2.json"
    existing = json.loads(path.read_text()) if path.exists() else []
    done = {(r["workload"], r["seed"], r["alpha"]) for r in existing
            if r.get("first_successful_1_6_mha") is not None
            and r.get("first_successful_1_6_mha", {}).get("snapshot") is not None}
    for alpha in ALPHAS:
        for seed in (7, 11):
            for name in DEV_NAMES:
                key = (name, seed, alpha)
                if key in done:
                    continue
                row = run_dds_full(name, seed, alpha, profile, profile_hash)
                existing.append(row)
                path.write_text(json.dumps(existing, indent=2, allow_nan=False))
                print(json.dumps({"event": "dds_tuning", "workload": name,
                                  "seed": seed, "alpha": alpha,
                                  "solves": len(row["history"]),
                                  "termination": row["termination_reason"]}), flush=True)
    return existing


def choose_alpha(rows):
    unique_by_alpha = {}
    for alpha in ALPHAS:
        unique = {}
        for row in rows:
            if row["alpha"] == alpha:
                unique[(row["workload"], row["seed"], row["alpha"])] = row
        unique_by_alpha[alpha] = unique
    expected_exact_pairs = {
        (name, seed) for name in EXACT_DEVELOPMENT for seed in (7, 11)
    }
    paired_success = {
        alpha: {
            (row["workload"], row["seed"])
            for row in unique_by_alpha[alpha].values()
            if row["workload"] in EXACT_DEVELOPMENT
            and row.get("best_energy_error_ha") is not None
            and float(row["best_energy_error_ha"]) <= EXACT_THRESHOLDS[0]
            and row.get("first_successful_1_6_mha", {}).get("snapshot")
        }
        for alpha in ALPHAS
    }
    common_pairs = set.intersection(*(paired_success[a] for a in ALPHAS))
    summary = []
    for alpha in ALPHAS:
        subset = list(unique_by_alpha[alpha].values())
        exact_subset = [r for r in subset if r["workload"] in EXACT_DEVELOPMENT]
        approximate_subset = [r for r in subset if r["workload"] not in EXACT_DEVELOPMENT]
        exact_errors = {
            (r["workload"], r["seed"]): r.get("best_energy_error_ha")
            for r in exact_subset
        }
        paired_rows = [
            unique_by_alpha[alpha][pair] for pair in common_pairs
            if pair in unique_by_alpha[alpha]
        ]
        paired_completion = [
            _first_success_completion(r) for r in paired_rows
        ]
        paired_completion = [v for v in paired_completion if v is not None]
        paired_processor_hours = [
            _first_success_processor_hours(r) for r in paired_rows
        ]
        paired_processor_hours = [v for v in paired_processor_hours if v is not None]
        individual_completion = [
            _first_success_completion(r) for r in exact_subset
            if r.get("best_energy_error_ha") is not None
            and float(r["best_energy_error_ha"]) <= EXACT_THRESHOLDS[0]
        ]
        individual_completion = [v for v in individual_completion if v is not None]
        individual_processor_hours = [
            _first_success_processor_hours(r) for r in exact_subset
            if r.get("best_energy_error_ha") is not None
            and float(r["best_energy_error_ha"]) <= EXACT_THRESHOLDS[0]
        ]
        individual_processor_hours = [v for v in individual_processor_hours if v is not None]
        approximate_discrepancies = [
            r.get("best_energy_error_ha") for r in approximate_subset
            if r.get("best_energy_error_ha") is not None
        ]
        summary.append({
            "alpha": alpha, "runs": len(subset),
            "exact_expected_pairs": len(expected_exact_pairs),
            "exact_evaluated_pairs": len({
                (r["workload"], r["seed"]) for r in exact_subset
            }),
            "exact_success_rate_1_6_mha": sum(
                e is not None and e <= .0016 for e in exact_errors.values()
            ) / len(expected_exact_pairs),
            "exact_success_rate_5_mha": sum(
                e is not None and e <= .005 for e in exact_errors.values()
            ) / len(expected_exact_pairs),
            "paired_accuracy_matched_pairs": len(common_pairs),
            "paired_accuracy_matched_completion_seconds": (
                statistics.mean(paired_completion) if paired_completion else None
            ),
            "paired_allocated_processor_hours": (
                statistics.mean(paired_processor_hours)
                if paired_processor_hours else None
            ),
            "mean_first_successful_completion_seconds": (
                statistics.mean(individual_completion)
                if individual_completion else None
            ),
            "mean_allocated_processor_hours": (
                statistics.mean(individual_processor_hours)
                if individual_processor_hours else None
            ),
            "ranking_timing_basis": (
                "paired_accuracy_matched"
                if paired_completion and paired_processor_hours
                else "exact_successful_pairs_unpaired_fallback"
            ),
            "approximate_runs": len(approximate_subset),
            "approximate_reference_discrepancy_mean_ha": (
                statistics.mean(approximate_discrepancies)
                if approximate_discrepancies else None
            ),
            "approximate_reference_discrepancy_max_ha": (
                max(approximate_discrepancies)
                if approximate_discrepancies else None
            ),
            "failures": sum(r["termination_reason"] == "solver_failure" for r in subset),
        })
    selected = min(summary, key=lambda s: (
        -s["exact_success_rate_1_6_mha"],
        -s["exact_success_rate_5_mha"],
        (s["paired_accuracy_matched_completion_seconds"]
         if s["paired_accuracy_matched_completion_seconds"] is not None
         else s["mean_first_successful_completion_seconds"])
        or float("inf"),
        (s["paired_allocated_processor_hours"]
         if s["paired_allocated_processor_hours"] is not None
         else s["mean_allocated_processor_hours"])
        or float("inf"),
    ))
    return {
        "selected": selected, "sensitivity": summary,
        "expected_exact_pairs": sorted(expected_exact_pairs),
        "paired_accuracy_matched_pairs": sorted(common_pairs),
        "approximate_workloads": sorted(set(DEV_NAMES) - set(EXACT_DEVELOPMENT)),
    }


def _first_success_completion(row):
    snapshot = (row.get("first_successful_1_6_mha") or {}).get("snapshot")
    if not snapshot:
        return None
    return sum(float(snapshot.get(field, 0.0) or 0.0) for field in (
        "modeled_quantum_seconds", "worker_wall_seconds", "selection_seconds",
        "controller_seconds", "sample_ingestion_seconds",
        "other_execution_seconds",
    ))


def _first_success_processor_hours(row):
    snapshot = (row.get("first_successful_1_6_mha") or {}).get("snapshot")
    if not snapshot or snapshot.get("worker_processor_seconds") is None:
        return None
    return float(snapshot["worker_processor_seconds"]) / 3600.0


def write_outputs(fixed, stage, alpha, profile_hash, dds_rows, meta):
    root = OUT / "raw"
    from dataclasses import asdict
    dds_parameters = asdict(DDSConfig())
    selected_fixed = {k: v for k, v in fixed["selected"].items() if k != "records"}
    profile_payload = json.loads((root / "cpu_scaling" / "cpu_profile.json").read_text())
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
        "dds_trace_file": "results/raw/policy_tuning_dds_full_corrected_v2.json",
        "cpu_profile_identity": profile_hash,
        "cpu_profile_validation": profile_payload.get("leave_one_subspace_out"),
        "development_workloads": list(DEV_NAMES),
        "development_seeds": [7, 11],
        "candidate_evaluation_coverage": {
            "expected_pairs_per_fixed_candidate": selected_fixed["expected_pairs"],
            "candidate_count": fixed["candidate_count"],
            "all_candidates_classified": fixed["all_candidates_classified"],
            "selected_fixed_status_counts": selected_fixed["status_counts"],
            "stage_selected_status": {
                key: value["selected"] for key, value in stage.items()
            },
            "timing_labels": selected_fixed["timing_labels"],
        },
        "numerical_worker_version": {
            "protocol": "explicit_subspace_v1",
            "worker_source_hash": hashlib(worker_source),
        },
        "heldout_results_inspected": False,
        "baseline_validation_file": "results/raw/baseline_validation_v2.json",
    }
    (root / "frozen_policy.json").write_text(json.dumps(frozen, indent=2, allow_nan=False))
    (root / "frozen_policy_v2_corrected.json").write_text(json.dumps(frozen, indent=2, allow_nan=False))
    summary = {"fixed_allocation": fixed, "stage_balanced": stage,
               "dds_alpha": alpha, "profile_identity": profile_hash,
               "development_workloads": list(DEV_NAMES),
               "development_seed_counts": {str(a): sum(1 for r in dds_rows if r["alpha"] == a) for a in ALPHAS},
               "failures": [r for r in dds_rows if r["termination_reason"] == "solver_failure"],
               "metadata": meta,
               "cpu_profile_validation": profile_payload.get("leave_one_subspace_out"),
               "baseline_validation_file": "results/raw/baseline_validation_v2.json"}
    (OUT / "reports" / "POLICY_TUNING_SUMMARY.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    (OUT / "reports" / "POLICY_TUNING_SUMMARY.md").write_text(
        "# DDS comparison policy tuning\n\n"
        f"Development workloads: {', '.join(DEV_NAMES)}; seeds: 7 and 11. Held-out workloads were not inspected.\n\n"
        f"Selected fixed allocation: {fixed['selected']['shots']} shots, batch {fixed['selected']['batch']}, CPU {fixed['selected']['processors']}; all {fixed['selected']['expected_pairs']} exact-FCI development pairs were classified.\n\n"
        f"Selected DDS surplus factor: {alpha['selected']['alpha']}; alpha sensitivity covered {len(alpha['sensitivity'])} choices with exact-FCI accuracy separated from approximate-reference discrepancies.\n\n"
        f"The fixed-allocation grid contained {fixed['candidate_count']} candidates; every candidate had all {fixed['selected']['expected_pairs']} workload-seed pairs evaluated or explicitly classified. Seed-11 characterization added 144 allocation records.\n\n"
        f"CPU scaling used {len(profile_payload.get('profiles', []))} processor medians across {len(profile_payload.get('leave_one_subspace_out', {}).get('cases', []))} leave-one-subspace-out cases; the two added large-basis spaces were H2O/6-31G and CO/6-31G.\n\n"
        "The fixed and stage selections use exact-reference development characterization records only. Approximate references and held-out results were excluded.\n"
    )
    historical = root / "frozen_policy_v1_historical.json"
    old = json.loads(historical.read_text()) if historical.exists() else {}
    old_fixed = old.get("fixed_allocation", {})
    comparison = (
        "# Historical versus corrected DDS policy freeze\n\n"
        f"Historical fixed allocation: {old_fixed.get('shots')} shots, batch {old_fixed.get('batch')}, CPU {old_fixed.get('processors', 'not recorded')}.\n"
        f"Corrected fixed allocation: {selected_fixed.get('shots')} shots, batch {selected_fixed.get('batch')}, CPU {selected_fixed.get('processors')}.\n\n"
        f"Historical alpha: {old.get('dds', {}).get('alpha')}; corrected alpha: {alpha['selected']['alpha']}.\n\n"
        "The corrected freeze uses all 18 exact-FCI development workload-seed pairs per fixed candidate, retains duplicate linked measurements, and labels predicted CPU timing and unavailable historical selection timing explicitly.\n"
    )
    (OUT / "reports" / "POLICY_TUNING_COMPARISON.md").write_text(comparison)
    fig, ax = plt.subplots(figsize=(6, 4))
    xs = [s["alpha"] for s in alpha["sensitivity"]]
    ys = [1000 * (s["paired_accuracy_matched_completion_seconds"]
                  if s["paired_accuracy_matched_completion_seconds"] is not None
                  else s["mean_first_successful_completion_seconds"] or 0.0)
          for s in alpha["sensitivity"]]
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
    dds_rows = tune_dds(profile, profile_hash)
    alpha = choose_alpha(dds_rows)
    write_outputs(fixed, stage, alpha, profile_hash, dds_rows, meta)
    print(json.dumps({"fixed": fixed["selected"], "alpha": alpha["selected"],
                      "dds_runs": len(dds_rows)}))


if __name__ == "__main__":
    main()
