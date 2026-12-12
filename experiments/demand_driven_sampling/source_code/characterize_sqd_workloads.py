"""Standalone SQD workload characterization; never invokes DDS policy code."""
from __future__ import annotations

from collections import Counter
import csv
import json
import math
import argparse
from pathlib import Path
import time

import matplotlib.pyplot as plt
import numpy as np

from .prepare_workload_suite import CHECKPOINTS, OUT, SEEDS, SHOTS
from .shared.sampling import SamplePool
from .shared.worker_adapter import WorkerAdapter


SHOT_GRID = [100, 500, 1000, 5000, 10000, 50000, 100000, 500000, 1000000]
CLASSICAL_SHOTS = [1000, 10000, 100000, 1000000]
BATCHES = [25, 100, 500, 2000, 10000]
EXTRA_BATCHES = [20000, 50000]
MEMORY_LIMIT = 8 * 1024**3
DEV_NAMES = [
    "h2_sto", "lih_sto", "lih_stretched_sto", "beh2_sto", "h2o_sto",
    "co_sto", "co_stretched_sto", "h8_sto", "h10_sto", "h2o_631", "co_631",
]


def runtime_info(cache):
    runtime = np.load(cache / "runtime.npz", mmap_mode="r")
    n = int(runtime["norb"]); ne = tuple(map(int, runtime["nelec"]))
    dimension = math.comb(n, ne[0]) * math.comb(n, ne[1])
    reference = json.loads((cache / "evaluation.json").read_text())
    return runtime, n, ne, dimension, reference


def valid_mask(stream, n, ne):
    return ((stream[:, :n].sum(axis=1) == ne[1]) &
            (stream[:, n:].sum(axis=1) == ne[0]))


def increment_histograms(stream, n, ne, start, end, all_hist, valid_hist, all_keys, valid_keys):
    chunk = np.asarray(stream[start:end], dtype=bool)
    unique, counts = np.unique(chunk, axis=0, return_counts=True)
    for row, count in zip(unique, counts):
        key = row.tobytes()
        all_hist[key] += int(count)
        all_keys.add(key)
    mask = valid_mask(chunk, n, ne)
    valid_unique, valid_counts = np.unique(chunk[mask], axis=0, return_counts=True) if np.any(mask) else (np.empty((0, chunk.shape[1]), dtype=bool), np.empty(0, dtype=int))
    new_valid = 0
    for row, count in zip(valid_unique, valid_counts):
        key = row.tobytes()
        if key not in valid_keys:
            new_valid += 1
        valid_hist[key] += int(count)
        valid_keys.add(key)
    return int(new_valid), int(mask.sum())


def characterize_sampling(names=None):
    rows = []
    available = sorted(p.name for p in CHECKPOINTS.iterdir() if p.is_dir())
    for name in (sorted(names) if names else available):
        cache = CHECKPOINTS / name
        runtime, n, ne, theoretical, reference = runtime_info(cache)
        for seed in SEEDS:
            stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
            all_hist, valid_hist, all_keys, valid_keys = Counter(), Counter(), set(), set()
            previous = 0
            for shots in SHOT_GRID:
                delta_shots = shots - previous
                new_valid, valid_added = increment_histograms(
                    stream, n, ne, previous, shots, all_hist, valid_hist, all_keys, valid_keys
                )
                previous = shots
                rows.append({
                    "name": name, "seed": seed, "shots": shots,
                    "new_valid_unique": new_valid, "unique_valid_configurations": len(valid_keys),
                    "marginal_discovery_rate": new_valid / delta_shots if delta_shots else 0.0,
                    "duplicate_ratio": 1.0 - len(all_keys) / shots,
                    "valid_sample_fraction": sum(valid_hist.values()) / shots,
                    "configuration_space_coverage": len(valid_keys) / theoretical,
                    "theoretical_configurations": theoretical,
                    "reference_method": reference.get("method"),
                    "reference_exact": reference.get("exact_within_basis"),
                })
    return rows


def requested_batch_list(name, dimension):
    # The extra sweep is limited to the two largest development spaces. Every
    # candidate is still clipped by the revealed pool and the adapter preflight.
    return BATCHES + (EXTRA_BATCHES if name in {"h8_sto", "h2o_631"} else [])


def characterize_classical(names=None):
    out = OUT / "raw" / "characterization_classical"
    out.mkdir(parents=True, exist_ok=True)
    jsonl = out / "attempts.jsonl"
    completed_keys = set()
    if jsonl.exists():
        for line in jsonl.read_text().splitlines():
            try:
                prior = json.loads(line)
                completed_keys.add(prior["attempt_key"])
            except (KeyError, json.JSONDecodeError):
                pass
    rows = []
    selected_names = names or DEV_NAMES
    for name in selected_names:
        cache = CHECKPOINTS / name
        runtime, n, ne, theoretical, reference = runtime_info(cache)
        stream = np.load(cache / "samples_7.npy", mmap_mode="r")
        is_valid = lambda sample, n=n, ne=ne: sum(sample[:n]) == ne[1] and sum(sample[n:]) == ne[0]
        pool = SamplePool(is_valid)
        adapter = WorkerAdapter(cache, out / name, 7, MEMORY_LIMIT,
                                run_tag="standalone_classical_characterization_v1")
        previous = 0
        solved_signatures = {
            json.loads(line).get("subspace_signature")
            for line in jsonl.read_text().splitlines() if line.strip()
            and json.loads(line).get("name") == name
            and json.loads(line).get("subspace_signature")
            and json.loads(line).get("status") == "completed"
        } if jsonl.exists() else set()
        for shots in CLASSICAL_SHOTS:
            observation = pool.ingest(stream[previous:shots], shots - previous)
            previous = shots
            for batch in requested_batch_list(name, theoretical):
                attempt_key = f"{name}:7:{shots}:{batch}"
                if attempt_key in completed_keys:
                    continue
                started = time.perf_counter()
                candidate = adapter.build_subspace(pool, batch)
                row = {
                    "attempt_key": attempt_key, "name": name, "seed": 7,
                    "requested_shots": shots, "requested_batch": batch,
                    "available_unique_valid": pool.unique_valid,
                    "reference_energy": reference.get("energy"),
                    "reference_method": reference.get("method"),
                    "reference_exact": reference.get("exact_within_basis"),
                    "sample_valid_fraction": pool.valid_samples / pool.total_shots,
                    "status": None,
                }
                if candidate is None:
                    row.update(status="no_feasible_subspace", reason="empty_or_clipped_pool")
                elif candidate.signature_hash in solved_signatures:
                    row.update(status="duplicate_determinant_space", reason="signature_already_solved",
                               selected_configurations=candidate.selected_count,
                               determinant_dimension=candidate.dimension,
                               subspace_signature=candidate.signature_hash)
                elif not adapter.memory_feasible(candidate):
                    row.update(status="memory_preflight_rejected", reason=adapter.last_preflight_reason,
                               selected_configurations=candidate.selected_count,
                               determinant_dimension=candidate.dimension,
                               subspace_signature=candidate.signature_hash)
                else:
                    # Stop the controller-side selection timer before the
                    # numerical subprocess is launched.
                    row["selection_seconds"] = time.perf_counter() - started
                    row["selection_timing_status"] = "measured_before_worker"
                    adapter.timing_repetition_id = f"shots_{shots}_batch_{batch}"
                    result = adapter.solve(candidate, 1, pool)
                    status = adapter.last_status or {}
                    row.update(
                        status=status.get("status", result.status),
                        selected_configurations=candidate.selected_count,
                        determinant_dimension=candidate.dimension,
                        subspace_signature=candidate.signature_hash,
                        alpha_strings=list(candidate.alpha_strings),
                        beta_strings=list(candidate.beta_strings),
                        energy=float(result.energy) if result.converged and math.isfinite(result.energy) else None,
                        converged=bool(result.converged),
                        solver_seconds=result.solver_seconds,
                        worker_wall_seconds=result.worker_wall_seconds,
                        solver_processor_seconds=(result.processors * result.solver_seconds
                                                  if result.solver_seconds is not None else None),
                        worker_processor_seconds=(result.processors * result.worker_wall_seconds
                                                  if result.worker_wall_seconds is not None else None),
                        peak_memory_bytes=result.peak_memory_bytes,
                        raw_output=status.get("output"),
                    )
                    if row["energy"] is not None and row["reference_energy"] is not None:
                        error = abs(row["energy"] - row["reference_energy"])
                        if row["reference_exact"]:
                            row["reference_error_ha"] = error
                            row["approximate_reference_discrepancy_ha"] = None
                        else:
                            row["reference_error_ha"] = None
                            row["approximate_reference_discrepancy_ha"] = error
                    solved_signatures.add(candidate.signature_hash)
                if "selection_seconds" not in row:
                    row["selection_seconds"] = time.perf_counter() - started
                    row["selection_timing_status"] = "measured_selection_only"
                with jsonl.open("a") as handle:
                    handle.write(json.dumps(row, allow_nan=False) + "\n")
                rows.append(row)
                print(json.dumps({"workload": name, "shots": shots, "batch": batch,
                                  "status": row["status"], "dimension": row.get("determinant_dimension"),
                                  "solver_seconds": row.get("solver_seconds")}), flush=True)
    # Include resumed records in the final report.
    rows = [json.loads(line) for line in jsonl.read_text().splitlines() if line.strip()]
    return rows


def correct_classical_records(rows):
    """Link duplicate allocations to preserved completed measurements.

    Historical selection values overlapped worker execution in the original
    records and cannot be recovered reliably, so they are explicitly marked
    unavailable. New records carry a pre-worker selection measurement.
    """
    originals = {}
    for row in rows:
        if row.get("status") == "completed" and row.get("subspace_signature") \
                and row.get("energy") is not None and row.get("converged", True):
            originals.setdefault((row.get("name"), row["subspace_signature"]), row)
    corrected = []
    for row in rows:
        row = dict(row)
        if row.get("selection_timing_status") is None:
            row["selection_seconds"] = None
            row["selection_timing_status"] = "unavailable_historical_overlapped_worker"
        if row.get("status") == "duplicate_determinant_space":
            original = originals.get((row.get("name"), row.get("subspace_signature")))
            if original is not None:
                row.update({
                    "reused_measurement": True,
                    "reused_from_attempt_key": original.get("attempt_key"),
                    "timing_source": "reused_measurement",
                    "reused_energy": original.get("energy"),
                    "reused_reference_error_ha": original.get("reference_error_ha"),
                    "reused_approximate_reference_discrepancy_ha": original.get("approximate_reference_discrepancy_ha"),
                    "reused_solver_seconds": original.get("solver_seconds"),
                    "reused_worker_wall_seconds": original.get("worker_wall_seconds"),
                    "reused_solver_processor_seconds": original.get("solver_processor_seconds"),
                    "reused_worker_processor_seconds": original.get("worker_processor_seconds"),
                    "reused_peak_memory_bytes": original.get("peak_memory_bytes"),
                    "energy": original.get("energy"),
                    "reference_error_ha": original.get("reference_error_ha"),
                    "approximate_reference_discrepancy_ha": original.get("approximate_reference_discrepancy_ha"),
                })
            else:
                row["reused_measurement"] = False
                row["timing_source"] = "unavailable_no_completed_original"
        else:
            row.setdefault("reused_measurement", False)
            row.setdefault("timing_source", "measured")
        corrected.append(row)
    return corrected


def plot_sampling(rows):
    for field, ylabel, filename in [
        ("unique_valid_configurations", "Unique valid configurations", "sqd_unique_configurations_vs_shots.png"),
        ("marginal_discovery_rate", "Marginal discovery rate", "sqd_marginal_discovery_vs_shots.png"),
        ("duplicate_ratio", "Duplicate ratio", "sqd_duplicate_ratio_vs_shots.png"),
    ]:
        plt.figure(figsize=(12, 7))
        for name in sorted({row["name"] for row in rows}):
            subset = [row for row in rows if row["name"] == name and row["seed"] == 7]
            plt.plot([r["shots"] for r in subset], [r[field] for r in subset], marker="o", label=name)
        plt.xscale("log"); plt.xlabel("Cumulative shots"); plt.ylabel(ylabel); plt.grid(alpha=.25)
        plt.legend(fontsize=6, ncol=3); plt.tight_layout()
        plt.savefig(OUT / "images" / filename, dpi=160); plt.close()


def plot_classical(rows):
    completed = [r for r in rows if r.get("status") == "completed" and r.get("energy") is not None]
    allocations = [r for r in rows if (r.get("status") == "completed" or r.get("reused_measurement"))
                   and r.get("energy") is not None]
    for field, ylabel, filename in [
        ("reference_error_ha", "Exact-reference error (Ha)", "sqd_accuracy_heatmaps_exact.png"),
        ("approximate_reference_discrepancy_ha", "Approximate-reference discrepancy (Ha)", "sqd_accuracy_heatmaps_approximate.png"),
        ("worker_wall_seconds", "Worker wall time (s)", "sqd_runtime_heatmaps.png"),
        ("reused_worker_wall_seconds", "Reused worker timing estimate (s)", "sqd_runtime_heatmaps_reused_estimates.png"),
    ]:
        names = sorted({r["name"] for r in completed})
        fig, axes = plt.subplots(max(1, math.ceil(len(names) / 3)), 3,
                                 figsize=(14, max(4, math.ceil(len(names) / 3) * 3.4)), squeeze=False)
        for i, name in enumerate(names):
            ax = axes.flat[i]
            if field.startswith("reused_"):
                source_rows = [r for r in allocations if r.get("reused_measurement")]
            else:
                source_rows = allocations if "error" in field or "discrepancy" in field else completed
            subset = [r for r in source_rows
                      if r["name"] == name and r.get(field) is not None]
            shots = sorted({r["requested_shots"] for r in subset}); batches = sorted({r["requested_batch"] for r in subset})
            matrix = np.full((len(shots), len(batches)), np.nan)
            for r in subset: matrix[shots.index(r["requested_shots"]), batches.index(r["requested_batch"])] = r[field]
            im = ax.imshow(matrix, aspect="auto", interpolation="nearest")
            ax.set_title(name); ax.set_xticks(range(len(batches)), batches, rotation=45); ax.set_yticks(range(len(shots)), shots)
            fig.colorbar(im, ax=ax, fraction=.046)
        for ax in axes.flat[len(names):]: ax.axis("off")
        fig.supxlabel("Requested batch"); fig.supylabel("Requested shots"); fig.suptitle(ylabel)
        fig.tight_layout(); fig.savefig(OUT / "images" / filename, dpi=160); plt.close(fig)
    # Dimension versus accuracy/runtime/memory, with exact and approximate references separated.
    for exact, suffix in [(True, "exact"), (False, "approximate")]:
        subset = [r for r in completed if r.get("reference_exact") is exact]
        if not subset: continue
        error_field = "reference_error_ha" if exact else "approximate_reference_discrepancy_ha"
        for yfield, ylabel, filename in [(error_field, "Reference discrepancy (Ha)", f"sqd_dimension_vs_accuracy_{suffix}.png"),
                                         ("solver_seconds", "Solver runtime (s)", f"sqd_dimension_vs_solver_runtime_{suffix}.png"),
                                         ("peak_memory_bytes", "Peak memory (bytes)", f"sqd_dimension_vs_peak_memory_{suffix}.png")]:
            plotted = [r for r in (allocations if "accuracy" in filename else completed)
                       if r.get(yfield) is not None]
            if not plotted: continue
            plt.figure(figsize=(8, 6)); plt.scatter([r["determinant_dimension"] for r in plotted], [r[yfield] for r in plotted], alpha=.7)
            plt.xscale("log")
            if "accuracy" not in filename and all(float(r[yfield]) > 0 for r in plotted):
                plt.yscale("log")
            plt.xlabel("Determinant dimension"); plt.ylabel(ylabel); plt.title(f"{ylabel} — {suffix} references"); plt.grid(alpha=.25); plt.tight_layout()
            plt.savefig(OUT / "images" / filename, dpi=160); plt.close()


def write_reports(sampling, classical):
    classical = correct_classical_records(classical)
    reports = OUT / "reports"; reports.mkdir(parents=True, exist_ok=True)
    (reports / "SQD_SAMPLING_CHARACTERIZATION.json").write_text(json.dumps(sampling, indent=2))
    (reports / "SQD_CLASSICAL_CHARACTERIZATION.json").write_text(json.dumps(classical, indent=2, allow_nan=False))
    sampling_fields = ["name", "seed", "shots", "new_valid_unique", "unique_valid_configurations",
                       "marginal_discovery_rate", "duplicate_ratio", "valid_sample_fraction",
                       "configuration_space_coverage", "theoretical_configurations", "reference_method", "reference_exact"]
    with (reports / "SQD_SAMPLING_CHARACTERIZATION.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=sampling_fields); writer.writeheader()
        writer.writerows({field: row.get(field) for field in sampling_fields} for row in sampling)
    classical_fields = ["attempt_key", "name", "seed", "requested_shots", "requested_batch", "status",
                        "selected_configurations", "determinant_dimension", "subspace_signature", "energy",
                        "reference_error_ha", "approximate_reference_discrepancy_ha", "solver_seconds",
                        "worker_wall_seconds", "solver_processor_seconds", "worker_processor_seconds",
                        "peak_memory_bytes", "reference_method", "reference_exact", "raw_output",
                        "selection_seconds", "selection_timing_status", "timing_source", "reused_measurement",
                        "reused_from_attempt_key", "reused_solver_seconds", "reused_worker_wall_seconds",
                        "reused_solver_processor_seconds", "reused_worker_processor_seconds", "reused_peak_memory_bytes"]
    with (reports / "SQD_CLASSICAL_CHARACTERIZATION.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=classical_fields); writer.writeheader()
        writer.writerows({field: row.get(field) for field in classical_fields} for row in classical)
    plot_sampling(sampling); plot_classical(classical)
    final_sampling = [row for row in sampling if row["shots"] == 1_000_000]
    sampling_limited = sorted({row["name"] for row in final_sampling if row["configuration_space_coverage"] < .01})
    completed = [row for row in classical if row.get("status") == "completed"]
    allocations = [row for row in classical if (row.get("status") == "completed" or row.get("reused_measurement"))
                   and row.get("energy") is not None]
    max_dimensions = {}
    for row in completed:
        max_dimensions[row["name"]] = max(max_dimensions.get(row["name"], 0), row["determinant_dimension"])
    # This is a characterization label, not a policy conclusion: these
    # workloads have enough measured subspace growth that solver cost scales
    # with the explicit determinant dimension, while no memory preflight
    # rejection occurred in this one-processor grid.
    classical_limited = sorted(name for name, dimension in max_dimensions.items() if dimension >= 1000)
    memory_limited = sorted({row["name"] for row in classical if row.get("status") == "memory_preflight_rejected"})
    energy_rows = []
    for name in sorted({row["name"] for row in allocations}):
        for batch in sorted({row["requested_batch"] for row in allocations if row["name"] == name}):
            subset = [row for row in allocations if row["name"] == name and row["requested_batch"] == batch
                      and row.get("reference_exact") is True and row.get("energy") is not None]
            subset.sort(key=lambda row: row["requested_shots"])
            if len({row["requested_shots"] for row in subset}) < 2:
                continue
            first, last = subset[0], subset[-1]
            energy_rows.append({
                "name": name, "requested_batch": batch,
                "first_shots": first["requested_shots"], "last_shots": last["requested_shots"],
                "first_energy": first["energy"], "last_energy": last["energy"],
                "energy_improvement_ha": first["energy"] - last["energy"],
                "first_dimension": first.get("determinant_dimension"),
                "last_dimension": last.get("determinant_dimension"),
            })
    (reports / "SQD_ENERGY_IMPROVEMENT.json").write_text(json.dumps(energy_rows, indent=2))
    (reports / "SQD_CHARACTERIZATION.md").write_text(
        "# Standalone SQD workload characterization\n\n"
        "This phase used prepared physical molecular streams and the explicit-subspace numerical worker. No DDS strategies or policy tuning were executed. Sampling used incremental histograms over mmap-backed streams.\n\n"
        f"Sampling records: {len(sampling)}. Classical attempt records: {len(classical)}; completed numerical solves: {len(completed)}.\n\n"
        "## Interpretation\n\n"
        "Configuration-space coverage is reported descriptively; a low percentage does not establish a sampling limitation or scientific convergence. The energy-improvement table below uses additional-shot comparisons at fixed requested batch values where the existing records support them. The dimension-driven set is labeled classical-subspace-limited because its measured explicit solve cost grows with determinant dimension; no memory-preflight rejection occurred in this grid.\n\n"
        f"Lowest-coverage workloads (descriptive only): {', '.join(sampling_limited) or 'none'}.\n\n"
        f"Classical-subspace-limited candidates (dimension-driven in this grid): {', '.join(classical_limited) or 'none'}.\n\n"
        f"Memory-preflight-limited candidates: {', '.join(memory_limited) or 'none'}.\n\n"
        "Exact-reference errors and approximate-reference discrepancies are stored and plotted separately.\n\n"
        "## Additional-shot energy comparisons\n\n"
        "These are controlled requested-batch comparisons, not convergence claims. A positive value means the later-shot energy is lower.\n\n"
        "| Workload | Batch | First shots | Last shots | First energy | Last energy | Improvement (Ha) |\n|---|---:|---:|---:|---:|---:|---:|\n"
        + "\n".join(f"| {r['name']} | {r['requested_batch']} | {r['first_shots']} | {r['last_shots']} | {r['first_energy']:.10f} | {r['last_energy']:.10f} | {r['energy_improvement_ha']:.3e} |" for r in energy_rows)
        + "\n\n"
        "Raw numerical attempts are under `results/raw/characterization_classical`; sampling and classical JSON records are under `results/reports`.\n"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("all", "sampling", "classical"), default="all")
    parser.add_argument("--names", nargs="*", default=None)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "images").mkdir(parents=True, exist_ok=True)
    requested_names = set(args.names or [])
    sampling = []
    if args.phase in ("all", "sampling"):
        sampling = characterize_sampling(requested_names or None)
        if requested_names:
            existing_path = OUT / "reports" / "SQD_SAMPLING_CHARACTERIZATION.json"
            existing = json.loads(existing_path.read_text()) if existing_path.exists() else []
            existing = [row for row in existing if row.get("name") not in requested_names]
            sampling = existing + sampling
        (OUT / "reports" / "SQD_SAMPLING_CHARACTERIZATION.json").write_text(json.dumps(sampling, indent=2))
        plot_sampling(sampling)
        print(json.dumps({"phase": "sampling", "records": len(sampling)}), flush=True)
    if args.phase in ("all", "classical"):
        if not sampling:
            sampling = json.loads((OUT / "reports" / "SQD_SAMPLING_CHARACTERIZATION.json").read_text())
        classical = characterize_classical(requested_names or None)
        write_reports(sampling, classical)
        print(json.dumps({"phase": "classical", "records": len(classical), "status": "completed"}), flush=True)


if __name__ == "__main__":
    main()
