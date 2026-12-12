"""Dedicated sequential CPU-scaling measurements for explicit SQD subspaces."""
from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .prepare_workload_suite import CHECKPOINTS, OUT
from .shared.config import DDSConfig
from .shared.cpu_profile import choose_processors
from .shared.sampling import SamplePool
from .shared.worker_adapter import CPUProfileTable, WorkerAdapter


CPU_CHOICES = (1, 2, 4, 8, 16)
REPETITIONS = 3
MEMORY_LIMIT = 8 * 1024**3
DEFAULT_SPECS = (
    {"name": "h2_sto", "shots": 1000, "batch": 25, "scale": "small"},
    {"name": "lih_sto", "shots": 1_000_000, "batch": 25, "scale": "small"},
    {"name": "beh2_sto", "shots": 1_000_000, "batch": 100, "scale": "medium"},
    {"name": "h2o_sto", "shots": 1_000_000, "batch": 100, "scale": "medium"},
    {"name": "co_sto", "shots": 1_000_000, "batch": 2000, "scale": "large"},
    {"name": "h8_sto", "shots": 1_000_000, "batch": 2000, "scale": "large"},
    {"name": "h10_sto", "shots": 1_000_000, "batch": 2000, "scale": "large"},
    {"name": "h2o_631", "shots": 1_000_000, "batch": 2000, "scale": "largest"},
    {"name": "co_631", "shots": 1_000_000, "batch": 2000, "scale": "largest"},
)


def _validity(cache):
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    na, nb = map(int, runtime["nelec"])
    return lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na


def select_subspace(spec, seed=7):
    cache = CHECKPOINTS / spec["name"]
    stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
    shots = int(spec["shots"])
    if len(stream) < shots:
        raise RuntimeError(f"sample stream has only {len(stream)} shots")
    pool = SamplePool(_validity(cache))
    pool.ingest(stream[:shots], shots)
    adapter = WorkerAdapter(cache, OUT / "raw" / "cpu_scaling", seed, MEMORY_LIMIT,
                            run_tag="selection")
    subspace = adapter.build_subspace(pool, min(int(spec["batch"]), pool.unique_valid))
    if subspace is None:
        raise RuntimeError("no feasible sampled subspace")
    if not adapter.memory_feasible(subspace):
        raise RuntimeError(f"memory preflight rejected: {adapter.last_preflight_reason}")
    return cache, subspace, pool


def measurement_row(spec, subspace, adapter, result, processors, repetition, started):
    status = adapter.last_status or {}
    completed = status.get("status") == "completed"
    measurement = status.get("measurement") or {}
    actual_dimension = measurement.get("determinant_dimension", subspace.dimension)
    actual_signature = measurement.get("subspace_signature", subspace.signature_hash)
    actual_threads = measurement.get("actual_pyscf_threads")
    if completed:
        assert actual_dimension == subspace.dimension
        assert actual_signature == subspace.signature_hash
        assert actual_threads == processors
    return {
        "workload": spec["name"],
        "scale": spec["scale"],
        "seed": 7,
        "requested_shots": spec["shots"],
        "requested_batch": spec["batch"],
        "determinant_dimension": subspace.dimension,
        "subspace_signature": subspace.signature_hash,
        "active_orbitals": adapter.n,
        "hamiltonian_fingerprint": adapter.hamiltonian_fingerprint,
        "alpha_strings": list(subspace.alpha_strings),
        "beta_strings": list(subspace.beta_strings),
        "processors": processors,
        "repetition": repetition,
        "status": status.get("status", result.status),
        "converged": bool(result.converged) if completed else False,
        "energy": result.energy if completed and result.converged else None,
        "solver_seconds": result.solver_seconds if completed else None,
        "worker_wall_seconds": result.worker_wall_seconds,
        "peak_memory_bytes": result.peak_memory_bytes,
        "actual_pyscf_threads": actual_threads,
        "error": status.get("error") or status.get("memory_termination_reason") or result.error,
        "elapsed_seconds_observed": time.perf_counter() - started,
        "raw_output": status.get("output"),
    }


def run(specs=DEFAULT_SPECS, seed=7, resume=True):
    root = OUT / "raw" / "cpu_scaling"
    root.mkdir(parents=True, exist_ok=True)
    raw_path = root / "raw_measurements.json"
    rows = json.loads(raw_path.read_text()) if resume and raw_path.exists() else []
    done = {(r["workload"], r["subspace_signature"], r["processors"], r["repetition"])
            for r in rows}
    spaces = {}
    selected_spaces = {}
    for spec in specs:
        cache, subspace, pool = select_subspace(spec, seed)
        selected_spaces[spec["name"]] = (cache, subspace, pool)
        spaces[spec["name"]] = {
            "workload": spec["name"], "scale": spec["scale"], "seed": seed,
            "requested_shots": spec["shots"], "requested_batch": spec["batch"],
            "determinant_dimension": subspace.dimension,
            "subspace_signature": subspace.signature_hash,
            "alpha_strings": list(subspace.alpha_strings),
            "beta_strings": list(subspace.beta_strings),
            "active_orbitals": int(np.load(cache / "runtime.npz")["norb"]),
            "hamiltonian_fingerprint": hashlib_for(cache / "runtime.npz"),
            "unique_valid": pool.unique_valid,
        }
        print(json.dumps({"event": "selected_space", **{k: spaces[spec["name"]][k] for k in
              ("workload", "determinant_dimension", "subspace_signature", "unique_valid")}}), flush=True)
    for row in rows:
        selected = spaces.get(row.get("workload"))
        if selected:
            row.setdefault("active_orbitals", selected["active_orbitals"])
            row.setdefault("hamiltonian_fingerprint", selected["hamiltonian_fingerprint"])
    raw_path.write_text(json.dumps(rows, indent=2, allow_nan=False))
    for spec in specs:
        cache, subspace, pool = selected_spaces[spec["name"]]
        for processors in CPU_CHOICES:
            for repetition in range(REPETITIONS):
                key = (spec["name"], subspace.signature_hash, processors, repetition)
                if key in done:
                    continue
                adapter = WorkerAdapter(cache, root, seed, MEMORY_LIMIT,
                                        run_tag=f"cpu_scaling_{spec['name']}_{subspace.signature_hash}",
                                        timing_repetition_id=f"fresh_rep_{repetition}_{time.time_ns()}")
                started = time.perf_counter()
                try:
                    result = adapter.solve(subspace, processors, pool, fresh_retry=True)
                    row = measurement_row(spec, subspace, adapter, result, processors, repetition, started)
                except Exception as exc:
                    status = adapter.last_status or {}
                    row = {
                        "workload": spec["name"], "scale": spec["scale"], "seed": seed,
                        "requested_shots": spec["shots"], "requested_batch": spec["batch"],
                        "determinant_dimension": subspace.dimension,
                        "subspace_signature": subspace.signature_hash,
                        "active_orbitals": adapter.n,
                        "hamiltonian_fingerprint": adapter.hamiltonian_fingerprint,
                        "processors": processors, "repetition": repetition,
                        "status": "exception", "converged": False, "energy": None,
                        "solver_seconds": None, "worker_wall_seconds": status.get("wall_seconds"),
                        "peak_memory_bytes": status.get("aggregate_peak_rss_bytes", 0),
                        "actual_pyscf_threads": None, "error": repr(exc),
                        "elapsed_seconds_observed": time.perf_counter() - started,
                        "raw_output": status.get("output"),
                    }
                rows.append(row)
                raw_path.write_text(json.dumps(rows, indent=2, allow_nan=False))
                print(json.dumps({k: row.get(k) for k in
                      ("workload", "determinant_dimension", "processors", "repetition", "status", "solver_seconds", "worker_wall_seconds")}), flush=True)
    profile = build_profile(rows, spaces)
    (root / "cpu_profile.json").write_text(json.dumps(profile, indent=2, allow_nan=False))
    write_figures(rows, root / "figures")
    write_report(rows, spaces, root)
    return rows, profile


def hashlib_for(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_profile(rows, spaces):
    grouped = {}
    for row in rows:
        if row.get("status") != "completed" or not row.get("converged") or row.get("solver_seconds") is None:
            continue
        spec = spaces[row["workload"]]
        key = (row["workload"], row["subspace_signature"], row["processors"])
        grouped.setdefault(key, []).append(float(row["solver_seconds"]))
    profiles = []
    for (workload, signature, processors), values in sorted(grouped.items()):
        spec = spaces[workload]
        profiles.append({
            "workload": workload, "hamiltonian_fingerprint": spec["hamiltonian_fingerprint"],
            "active_orbitals": spec["active_orbitals"], "determinant_dimension": spec["determinant_dimension"],
            "subspace_signature": signature, "processors": processors,
            "median_solver_seconds": statistics.median(values), "successful_repetitions": len(values),
        })
    table = CPUProfileTable(profiles=profiles, neighbor_count=3)
    selections = []
    for spec in spaces.values():
        predictions = {}
        costs = {}
        for processors in CPU_CHOICES:
            prediction = table.predict(
                spec["determinant_dimension"], processors,
                active_orbitals=spec["active_orbitals"],
                hamiltonian_fingerprint=spec["hamiltonian_fingerprint"],
                subspace_signature=spec["subspace_signature"],
            )
            predictions[str(processors)] = prediction
            costs[str(processors)] = (
                prediction * (1 + 0.25 * processors)
                if prediction is not None else None
            )
        valid = [(value, int(processors)) for processors, value in costs.items()
                 if value is not None]
        selections.append({
            "workload": spec["workload"],
            "determinant_dimension": spec["determinant_dimension"],
            "predicted_seconds": predictions,
            "objective_cost": costs,
            "selected_processors": min(valid)[1] if valid else 1,
            "fallback_to_one_processor": not bool(valid),
        })
    energy_consistency = []
    for workload in spaces:
        selected = [r for r in rows if r.get("workload") == workload
                    and r.get("status") == "completed" and r.get("converged")]
        energies = [float(r["energy"]) for r in selected if r.get("energy") is not None]
        spread = max(energies) - min(energies) if energies else None
        energy_consistency.append({
            "workload": workload, "energy_spread_ha": spread,
            "within_1e-8_ha": spread is not None and spread <= 1e-8,
        })
    validation = leave_one_subspace_out(profiles)
    return {"processor_choices": list(CPU_CHOICES), "repetitions": REPETITIONS,
            "neighbor_count": 3, "distance": "log determinant dimension + log active orbitals",
            "profiles": profiles, "processor_selections": selections,
            "energy_consistency": energy_consistency,
            "leave_one_subspace_out": validation,
            "failed_repetitions": [r for r in rows if r.get("status") != "completed" or not r.get("converged")]}


def leave_one_subspace_out(profiles):
    """Validate predictions and CPU choice regret without self-neighbor leakage."""
    groups = sorted({(r["workload"], r["subspace_signature"]) for r in profiles})
    rows = []
    for workload, signature in groups:
        held = [r for r in profiles if r["workload"] == workload and r["subspace_signature"] == signature]
        train = [r for r in profiles if not (r["workload"] == workload and r["subspace_signature"] == signature)]
        if not train:
            continue
        table = CPUProfileTable(profiles=train, neighbor_count=3)
        target = held[0]
        predictions = {}
        measured = {}
        for processors in CPU_CHOICES:
            pred = table.predict(target["determinant_dimension"], processors,
                                 active_orbitals=target["active_orbitals"],
                                 hamiltonian_fingerprint=target.get("hamiltonian_fingerprint"),
                                 subspace_signature=target["subspace_signature"])
            actual = next((r["median_solver_seconds"] for r in held
                           if int(r["processors"]) == processors), None)
            predictions[str(processors)] = pred
            measured[str(processors)] = actual
        predicted_costs = {p: v * (1 + .25 * int(p)) for p, v in predictions.items() if v is not None}
        actual_costs = {p: v * (1 + .25 * int(p)) for p, v in measured.items() if v is not None}
        if not predicted_costs or not actual_costs:
            continue
        predicted_best = min(predicted_costs, key=predicted_costs.get)
        measured_best = min(actual_costs, key=actual_costs.get)
        rows.append({
            "workload": workload, "subspace_signature": signature,
            "determinant_dimension": target["determinant_dimension"],
            "predictions": predictions, "measured": measured,
            "predicted_best_processors": int(predicted_best),
            "measured_best_processors": int(measured_best),
            "selection_regret": actual_costs[predicted_best] - actual_costs[measured_best],
            "selection_regret_fraction": actual_costs[predicted_best] / actual_costs[measured_best] - 1.0,
        })
    return {"cases": rows,
            "mean_absolute_relative_prediction_error": (
                statistics.mean(
                    abs(row["predictions"][str(p)] - row["measured"][str(p)]) /
                    row["measured"][str(p)]
                    for row in rows for p in CPU_CHOICES
                    if row["predictions"].get(str(p)) is not None and row["measured"].get(str(p))
                ) if rows else None
            ),
            "mean_selection_regret_fraction": statistics.mean(
                row["selection_regret_fraction"] for row in rows
            ) if rows else None}


def _aggregate(rows):
    out = {}
    for r in rows:
        if r.get("status") == "completed" and r.get("converged") and r.get("solver_seconds") is not None:
            out.setdefault((r["workload"], r["determinant_dimension"], r["processors"]), []).append(r)
    return out


def write_figures(rows, directory):
    directory.mkdir(parents=True, exist_ok=True)
    grouped = _aggregate(rows)
    for ylabel, field, filename, transform in (
        ("Median solver runtime (s)", "solver_seconds", "solver_runtime_vs_processors.png", lambda x, p: x),
        ("Speedup relative to 1 processor", "solver_seconds", "speedup_vs_processors.png", None),
        ("Median allocated processor-seconds", "solver_seconds", "allocated_processor_seconds_vs_processors.png", lambda x, p: x * p),
        ("Median peak RSS (bytes)", "peak_memory_bytes", "peak_memory_vs_processors.png", lambda x, p: x),
    ):
        fig, ax = plt.subplots(figsize=(8, 5))
        for workload in sorted({k[0] for k in grouped}):
            dims = sorted({k[1] for k in grouped if k[0] == workload})
            if not dims: continue
            dim = dims[-1]
            base = grouped.get((workload, dim, 1))
            base_value = statistics.median(float(x[field]) for x in base) if base else None
            xs, ys = [], []
            for p in CPU_CHOICES:
                values = grouped.get((workload, dim, p))
                if not values: continue
                val = statistics.median(float(x[field]) for x in values)
                xs.append(p); ys.append(base_value / val if filename.startswith("speedup") and base_value else transform(val, p))
            if xs: ax.plot(xs, ys, marker="o", label=f"{workload} (D={dim})")
        ax.set(xlabel="Processors", ylabel=ylabel); ax.set_xticks(CPU_CHOICES); ax.grid(True, alpha=.3); ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(directory / filename, dpi=160); plt.close(fig)
    # Compare profile predictions with measured medians, using the same
    # three-neighbor rule used by the integrated processor selector.
    profiles = []
    for (workload, dimension, processors), values in grouped.items():
        sample = values[0]
        profiles.append({
            "workload": workload, "subspace_signature": sample["subspace_signature"],
            "determinant_dimension": dimension,
            "active_orbitals": int(sample.get("active_orbitals", 1)),
            "hamiltonian_fingerprint": sample.get("hamiltonian_fingerprint"),
            "processors": processors,
            "median_solver_seconds": statistics.median(float(x["solver_seconds"]) for x in values),
        })
    table = CPUProfileTable(profiles=profiles, neighbor_count=3)
    fig, ax = plt.subplots(figsize=(6, 5))
    measured, predicted = [], []
    for (workload, dimension, processors), values in grouped.items():
        sample = values[0]
        prediction = table.predict(
            dimension, processors,
            active_orbitals=sample.get("active_orbitals"),
            hamiltonian_fingerprint=sample.get("hamiltonian_fingerprint"),
        )
        if prediction is not None:
            measured.append(statistics.median(float(x["solver_seconds"]) for x in values))
            predicted.append(prediction)
    if measured:
        ax.scatter(measured, predicted, alpha=.8)
        lo, hi = min(measured + predicted), max(measured + predicted)
        ax.plot([lo, hi], [lo, hi], "k--", linewidth=1)
    ax.set(xlabel="Measured median solver runtime (s)", ylabel="Predicted runtime (s)"); ax.grid(True, alpha=.3); fig.tight_layout(); fig.savefig(directory / "predicted_vs_measured_runtime.png", dpi=160); plt.close(fig)


def write_report(rows, spaces, root):
    failures = [r for r in rows if r.get("status") != "completed" or not r.get("converged")]
    lines = ["# Dedicated DDS CPU scaling", "", "Sequential fresh repetitions using the explicit-subspace worker.", "", f"Rows: {len(rows)}; successful converged measurements: {len(rows)-len(failures)}; failed/non-converged: {len(failures)}.", "", "## Selected spaces", "", "| Workload | Dimension | Active orbitals | Signature |", "|---|---:|---:|---|"]
    for s in spaces.values(): lines.append(f"| {s['workload']} | {s['determinant_dimension']} | {s['active_orbitals']} | `{s['subspace_signature']}` |")
    lines += ["", "## Failed repetitions", ""]
    if failures:
        lines.append("| Workload | Dimension | Processors | Repetition | Status | Error |")
        lines.append("|---|---:|---:|---:|---|---|")
        for r in failures: lines.append(f"| {r['workload']} | {r['determinant_dimension']} | {r['processors']} | {r['repetition']} | {r['status']} | {r.get('error','')} |")
    else: lines.append("None.")
    lines += ["", "CPU choice objective remains `predicted_seconds * (1 + 0.25 * processors)`; no DDS sampling or batch policies were changed.", ""]
    (root / "CPU_SCALING_REPORT.md").write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args()
    run(resume=not args.no_resume)


if __name__ == "__main__":
    main()
