from __future__ import annotations

import json
from pathlib import Path
import statistics

import matplotlib.pyplot as plt

from .run_integration import OUT, VALIDATED, cache_for


def records():
    return [json.loads(path.read_text()) for path in sorted((OUT / "reports").glob("*_dds_*.json"))
            if path.name != "integration_summary.json"]


def main():
    rows = records()
    images = OUT / "images"; images.mkdir(parents=True, exist_ok=True)
    by_run = {(row["name"], row["variant"], row["seed"]): row for row in rows}
    for (name, variant, seed), row in by_run.items():
        reference = json.loads((cache_for(name) / "evaluation.json").read_text())
        history = row["history"]
        x = [item["iteration"] for item in history]
        fig, axes = plt.subplots(2, 2, figsize=(10, 7))
        axes[0, 0].plot([item["cumulative_shots"] for item in history], [item["unique_valid"] for item in history], marker="o")
        axes[0, 0].set(xlabel="Cumulative requested shots", ylabel="Unique valid configurations")
        axes[0, 1].plot(x, [item["selected_count"] for item in history], marker="o", label="selected")
        axes[0, 1].plot(x, [item["unique_valid"] for item in history], marker="o", label="available")
        axes[0, 1].set(xlabel="Iteration", ylabel="Configurations"); axes[0, 1].legend()
        axes[1, 0].plot(x, [item["determinant_dimension"] for item in history], marker="o")
        axes[1, 0].set(xlabel="Iteration", ylabel="Actual determinant dimension")
        errors = [abs(item["best_energy"] - reference["energy"]) * 1000 if item["best_energy"] is not None else None for item in history]
        axes[1, 1].plot(x, errors, marker="o")
        axes[1, 1].set(xlabel="Iteration", ylabel="Reference discrepancy (mHa)")
        fig.suptitle(f"{name} DDS trace: {variant}, seed {seed}"); fig.tight_layout()
        fig.savefig(images / f"{name}_{variant}_{seed}_trace.png", dpi=150); plt.close(fig)
    # Aggregate required execution plots, retaining independent trajectories.
    specs = [
        ("unique_vs_shots", "Cumulative shots", "Unique valid configurations", lambda r: ([x["cumulative_shots"] for x in r["history"]], [x["unique_valid"] for x in r["history"]], "")),
        ("discovery_vs_shots", "Cumulative shots", "Weighted discovery rate", lambda r: ([x["cumulative_shots"] for x in r["history"]], [x["discovery_rate"] or 0 for x in r["history"]], "")),
        ("available_selected", "Iteration", "Configurations", lambda r: ([x["iteration"] for x in r["history"]], [x["unique_valid"] for x in r["history"]], "available")),
        ("cumulative_shots", "Iteration", "Cumulative shots", lambda r: ([x["iteration"] for x in r["history"]], [x["cumulative_shots"] for x in r["history"]], "")),
        ("determinant_dimension", "Iteration", "Actual determinant dimension", lambda r: ([x["iteration"] for x in r["history"]], [x["determinant_dimension"] for x in r["history"]], "")),
        ("best_energy", "Iteration", "Best energy (Ha)", lambda r: ([x["iteration"] for x in r["history"]], [x["best_energy"] for x in r["history"]], "")),
        ("cpu_allocation", "Iteration", "Processors", lambda r: ([x["iteration"] for x in r["history"]], [x["processors"] for x in r["history"]], "")),
        ("solver_time", "Iteration", "Solver seconds", lambda r: ([x["iteration"] for x in r["history"]], [x["solver_seconds"] for x in r["history"]], "")),
    ]
    for stem, xlabel, ylabel, extractor in specs:
        fig, ax = plt.subplots(figsize=(8, 5))
        for key, row in sorted(by_run.items()):
            xs, ys, label = extractor(row)
            ax.plot(xs, ys, marker="o", label=f"{key[0]}/{key[1]}")
        ax.set(xlabel=xlabel, ylabel=ylabel); ax.legend(fontsize=6, ncol=2); fig.tight_layout()
        fig.savefig(images / f"dds_{stem}.png", dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 5))
    for key, row in sorted(by_run.items()):
        reference = json.loads((cache_for(key[0]) / "evaluation.json").read_text())["energy"]
        xs = [x["cumulative_shots"] for x in row["history"]]
        ys = [abs(x["best_energy"] - reference) * 1000 if x["best_energy"] is not None else None for x in row["history"]]
        ax.plot(xs, ys, marker="o", label=f"{key[0]}/{key[1]}")
    ax.set(xlabel="Cumulative shots", ylabel="Reference discrepancy (mHa)"); ax.legend(fontsize=6, ncol=2); fig.tight_layout()
    fig.savefig(images / "dds_reference_discrepancy.png", dpi=150); plt.close(fig)
    totals = {}
    for key, row in by_run.items():
        totals["/".join(map(str, key))] = row["resources"]
    fig, ax = plt.subplots(figsize=(9, 5))
    labels = list(totals); quantum = [totals[x]["modeled_quantum_seconds"] for x in labels]; classical = [totals[x]["measured_solver_seconds"] for x in labels]
    ax.bar(labels, quantum, label="Modeled quantum"); ax.bar(labels, classical, bottom=quantum, label="Measured solver")
    ax.set_ylabel("Seconds"); ax.set_title("Quantum/classical resource breakdown"); ax.tick_params(axis="x", labelrotation=90); ax.legend(); fig.tight_layout()
    fig.savefig(images / "dds_resource_breakdown.png", dpi=150); plt.close(fig)
    profile_path = OUT / "raw" / "cpu_profile_real.json"
    if profile_path.exists():
        profile = json.loads(profile_path.read_text())["medians"]
        for yname, field, ylabel in (("cpu_runtime", "median_solver_seconds", "Median solver seconds"), ("cpu_processor_seconds", None, "Allocated processor-seconds"), ("profile_dimension_runtime", "median_solver_seconds", "Median solver seconds"), ("profile_dimension_memory", "median_peak_memory_bytes", "Median peak RSS bytes")):
            fig, ax = plt.subplots(figsize=(8, 5))
            for dimension in sorted(set(row["dimension"] for row in profile)):
                subset = [row for row in profile if row["dimension"] == dimension]
                xs = [row["processors"] for row in subset] if yname.startswith("cpu_") else [dimension] * len(subset)
                if yname == "cpu_processor_seconds": ys = [row["median_solver_seconds"] * row["processors"] for row in subset]
                else: ys = [row[field] for row in subset]
                if yname.startswith("profile_dimension_"):
                    ax.scatter(xs, ys, label=f"D={dimension}")
                else: ax.plot(xs, ys, marker="o", label=f"D={dimension}")
            ax.set(xlabel="CPU count" if yname.startswith("cpu_") else "Determinant dimension", ylabel=ylabel); ax.legend(fontsize=7); fig.tight_layout()
            fig.savefig(images / f"{yname}.png", dpi=150); plt.close(fig)
    table = ["# DDS integration results", "", "Real molecular subprocess integration results using validated checkpoints and newly prepared STO-3G workloads.", "",
             "| Variant | Solves | Shots | Termination | Best energy | Measured solver s |", "|---|---:|---:|---|---:|---:|"]
    for (name, variant, seed), row in sorted(by_run.items()):
        table.append(f"| {name} / {variant} / {seed} | {len(row['history'])} | {row['resources']['requested_shots']} | {row['termination_reason']} | {row['resources']['best_energy']} | {row['resources']['measured_solver_seconds']:.6f} |")
    table += ["", "References are used only in this post-execution report. H2 reached only two valid configurations and did not expand; H8 and H12 produced multi-iteration classical expansions. Approximate references, if present in future runs, must be labeled here.", "", "Plots are under `results/images/`. Raw traces and subprocess artifacts are under `results/raw/`."]
    (OUT / "reports" / "RESULTS.md").write_text("\n".join(table))


if __name__ == "__main__":
    main()
