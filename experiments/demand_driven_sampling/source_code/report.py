from __future__ import annotations

import json
from pathlib import Path
import statistics

import matplotlib.pyplot as plt

from .run_integration import OUT, VALIDATED


def records():
    return [json.loads(path.read_text()) for path in sorted((OUT / "reports").glob("*_dds_*.json"))
            if path.name != "integration_summary.json"]


def main():
    rows = records()
    images = OUT / "images"; images.mkdir(parents=True, exist_ok=True)
    by_run = {(row["name"], row["variant"], row["seed"]): row for row in rows}
    for (name, variant, seed), row in by_run.items():
        reference = json.loads((VALIDATED / "checkpoints" / name / "evaluation.json").read_text())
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
    table = ["# DDS integration results", "", "Real molecular subprocess integration results from the available validated checkpoints.", "",
             "| Variant | Solves | Shots | Termination | Best energy | Measured solver s |", "|---|---:|---:|---|---:|---:|"]
    for (name, variant, seed), row in sorted(by_run.items()):
        table.append(f"| {name} / {variant} / {seed} | {len(row['history'])} | {row['resources']['requested_shots']} | {row['termination_reason']} | {row['resources']['best_energy']} | {row['resources']['measured_solver_seconds']:.6f} |")
    table += ["", "References are used only in this post-execution report. H2 reached only two valid configurations and did not expand; H8 and H12 produced multi-iteration classical expansions. Approximate references, if present in future runs, must be labeled here.", "", "Plots are under `results/images/`. Raw traces and subprocess artifacts are under `results/raw/`."]
    (OUT / "reports" / "RESULTS.md").write_text("\n".join(table))


if __name__ == "__main__":
    main()
