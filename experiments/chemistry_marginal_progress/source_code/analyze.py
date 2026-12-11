from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
import matplotlib.pyplot as plt

EXPERIMENT = Path(__file__).resolve().parents[1]
OUT = EXPERIMENT / "results"

def save_bar(path, labels, values, title, ylabel):
    path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(10, 4)); plt.bar(labels, values); plt.title(title); plt.ylabel(ylabel); plt.xticks(rotation=25, ha="right"); plt.tight_layout(); plt.savefig(path); plt.close()

def main():
    records = json.loads((OUT / "raw" / "comparison.json").read_text())
    completed = [r for r in records if r["status"] == "completed"]
    grouped = defaultdict(list)
    for record in completed: grouped[record["scheduler"]].append(record)
    summary = []
    for scheduler, group in sorted(grouped.items()):
        jobs = [job for record in group for job in record["jobs"]]
        errors = [x["absolute_error"] for record in group for x in record["evaluation_only"] if x["absolute_error"] is not None]
        summary.append({"scheduler": scheduler, "repetitions": len(group), "workloads": len(group[0]["workloads"]),
                        "mean_makespan_seconds": sum(r["makespan_seconds"] for r in group) / len(group),
                        "mean_shots_per_job": sum(j["requested_shots"] for j in jobs) / len(jobs),
                        "mean_processor_seconds_per_job": sum(j["processor_seconds"] for j in jobs) / len(jobs),
                        "max_absolute_error_evaluation_only": max(errors) if errors else None})
    processed = OUT / "processed"; processed.mkdir(parents=True, exist_ok=True)
    (processed / "comparison_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    labels = [x["scheduler"] for x in summary]
    save_bar(OUT/"images"/"all_strategies_makespan.png", labels, [x["mean_makespan_seconds"] for x in summary], "Mean workload completion time", "Seconds")
    save_bar(OUT/"images"/"all_strategies_shots.png", labels, [x["mean_shots_per_job"] for x in summary], "Mean quantum shots per job", "Shots")
    save_bar(OUT/"images"/"all_strategies_processor_seconds.png", labels, [x["mean_processor_seconds_per_job"] for x in summary], "Mean processor-seconds per job", "Processor-seconds")
    save_bar(OUT/"images"/"all_strategies_accuracy.png", labels, [x["max_absolute_error_evaluation_only"] or 0 for x in summary], "Maximum evaluation-only energy error", "Energy units")
    plt.figure(figsize=(10, 5))
    for scheduler, group in sorted(grouped.items()):
        points = [o for record in group for o in record["timeline"] if o.get("selected_utility") is not None]
        if points: plt.scatter([p["round"] for p in points], [p["selected_utility"] for p in points], label=scheduler)
    plt.xlabel("Round (points are independent job actions)"); plt.ylabel("Selected utility (progress/second)"); plt.title("Scheduling utility by strategy"); plt.legend(fontsize=7); plt.tight_layout(); plt.savefig(OUT/"images"/"strategy_utility_over_rounds.png"); plt.close()
    # One molecule-specific plot for the largest workload in the executed set.
    largest = max(completed[0]["workloads"], key=lambda x: x["active_orbitals"])
    plt.figure(figsize=(8, 4))
    for scheduler, group in sorted(grouped.items()):
        values = []
        for record in group:
            for job in record["jobs"]:
                if job["job_id"].startswith(largest["name"]): values.append(job["final_energy"])
        if values: plt.plot(range(len(values)), values, "o-", label=scheduler)
    plt.xlabel("Repetition"); plt.ylabel("Estimated energy"); plt.title(f"Energy for largest workload: {largest['name']}"); plt.legend(fontsize=7); plt.tight_layout(); plt.savefig(OUT/"images"/"largest_workload_energy.png"); plt.close()
    # Per-workload plots keep job trajectories separate and never connect jobs
    # from different molecules or repetitions.
    workload_names = [w["name"] for w in completed[0]["workloads"]]
    for workload in workload_names:
        observations = [(record["scheduler"], obs) for record in completed for obs in record["timeline"] if obs["job_id"].startswith(workload)]
        for metric, ylabel, suffix in [("unique", "Cumulative unique configurations", "unique"),
                                        ("new_unique", "New configurations per action", "new_unique"),
                                        ("marginal_unique_rate", "Marginal discovery rate", "marginal_rate"),
                                        ("configuration_coverage", "Valid configuration coverage", "coverage"),
                                        ("estimated_unseen_mass", "Estimated unseen probability mass", "unseen_mass"),
                                        ("sampling_entropy", "Sampling entropy", "entropy"),
                                        ("energy", "Estimated energy", "energy"),
                                        ("classical_seconds", "Classical execution seconds", "classical_time")]:
            plt.figure(figsize=(8, 4))
            for scheduler in sorted({s for s, _ in observations}):
                points = [(o["round"], o[metric]) for s, o in observations if s == scheduler and o.get(metric) is not None]
                if points: plt.plot([p[0] for p in points], [p[1] for p in points], "o-", label=scheduler)
            plt.xlabel("Iteration (per-job trajectories)"); plt.ylabel(ylabel); plt.title(f"{workload}: {ylabel}"); plt.legend(fontsize=6); plt.tight_layout(); plt.savefig(OUT/"images"/f"{workload}_{suffix}.png"); plt.close()
        plt.figure(figsize=(8, 4))
        for scheduler in sorted({s for s, _ in observations}):
            points = [(o["round"], o["duplicates"] / max(o["shots"] if "shots" in o else o["unique"] + o["duplicates"], 1)) for s, o in observations if o.get("duplicates") is not None]
            if points: plt.plot([p[0] for p in points], [p[1] for p in points], "o-", label=scheduler)
        plt.xlabel("Iteration (per-job trajectories)"); plt.ylabel("Duplicate ratio"); plt.title(f"{workload}: duplicate ratio"); plt.legend(fontsize=6); plt.tight_layout(); plt.savefig(OUT/"images"/f"{workload}_duplicate_ratio.png"); plt.close()
        # Quantum and classical intervals are drawn as separate lanes for one
        # job/repetition, avoiding false connections between unrelated jobs.
        first_job = next((record["timeline"] for record in completed if any(o["job_id"].startswith(workload) for o in record["timeline"])), [])
        first_job = [o for o in first_job if o["job_id"].startswith(workload)]
        if first_job:
            fig, ax = plt.subplots(figsize=(9, 3))
            for o in first_job:
                ax.plot([o["quantum_start_seconds"], o["quantum_end_seconds"]], [1, 1], linewidth=8, color="tab:blue")
                ax.plot([o["classical_start_seconds"], o["classical_end_seconds"]], [0, 0], linewidth=8, color="tab:orange")
            ax.set_yticks([0, 1]); ax.set_yticklabels(["Classical", "Quantum modeled"]); ax.set_xlabel("Modeled elapsed seconds"); ax.set_title(f"{workload}: quantum/classical resource timeline"); fig.tight_layout(); fig.savefig(OUT/"images"/f"{workload}_resource_timeline.png"); plt.close(fig)
        predicted_points = [(o["predicted_scientific_progress"], o["actual_scientific_progress"]) for _, o in observations if o.get("predicted_scientific_progress") is not None]
        if predicted_points:
            plt.figure(figsize=(6, 5)); plt.scatter([p[0] for p in predicted_points], [p[1] for p in predicted_points]); plt.xlabel("Predicted normalized scientific progress"); plt.ylabel("Observed normalized scientific progress"); plt.title(f"{workload}: predicted vs observed progress"); plt.tight_layout(); plt.savefig(OUT/"images"/f"{workload}_predicted_vs_observed_progress.png"); plt.close()
    # Cross-workload indicator plots from actual action observations.
    observations = [o for record in completed for o in record["timeline"]]
    for metric, ylabel, filename in [("determinant_dimension", "Determinant dimension", "batch_vs_determinant_dimension.png"),
                                     ("classical_seconds", "Classical seconds", "batch_vs_execution_time.png"),
                                     ("peak_rss_bytes", "Peak RSS bytes", "batch_vs_memory.png")]:
        plt.figure(figsize=(8, 4))
        for scheduler in sorted({record["scheduler"] for record in completed}):
            points = [o for record in completed if record["scheduler"] == scheduler for o in record["timeline"] if o.get(metric) is not None]
            plt.scatter([o["batch_size"] for o in points], [o[metric] for o in points], label=scheduler, alpha=.65)
        plt.xlabel("Requested classical batch size (scheduled traces)"); plt.ylabel(ylabel); plt.title(f"Batch size vs {ylabel}"); plt.legend(fontsize=6); plt.tight_layout(); plt.savefig(OUT/"images"/filename); plt.close()
    predicted = [o for o in observations if o.get("predicted_resource_cost_seconds") is not None]
    if predicted:
        plt.figure(figsize=(6, 5)); plt.scatter([o["predicted_resource_cost_seconds"] for o in predicted], [o["actual_resource_cost_seconds"] for o in predicted]); plt.xlabel("Predicted resource cost (seconds)"); plt.ylabel("Actual resource cost (seconds)"); plt.title("Predicted vs observed resource cost"); plt.tight_layout(); plt.savefig(OUT/"images"/"predicted_vs_observed_resource_cost.png"); plt.close()
    report = ["# RESULTS — Chemistry-informed marginal progress scheduling", "", "## Methodology", "", "Seven strategies were compared over two repetitions and six workloads: H2 at equilibrium, stretched H2, LiH, BeH2, H2O and N2 in STO-3G. Each job was allowed up to six adaptive iterations with configurable saturation/stagnation termination, a four-processor limit, an 8 GiB RSS safeguard and a modeled quantum cost of 0.0005 seconds per shot. Reference energies were evaluation-only.", "", "## Comparison", "", "| Strategy | Repetitions | Workloads | Mean makespan (s) | Mean shots/job | Mean processor-seconds/job | Max evaluation-only error |", "|---|---:|---:|---:|---:|---:|---:|"]
    report += [f"| {x['scheduler']} | {x['repetitions']} | {x['workloads']} | {x['mean_makespan_seconds']:.6f} | {x['mean_shots_per_job']:.1f} | {x['mean_processor_seconds_per_job']:.6f} | {x['max_absolute_error_evaluation_only']!s} |" for x in summary]
    failed = [r for r in records if r["status"] != "completed"]
    report += ["", f"Completed runs: {len(completed)}; failed runs: {len(failed)}.", "", "## Interpretation", "", "The proposed policy and every baseline used the same shared SQD execution path and event-based resource model. Quantum requests are serialized on a modeled quantum resource while classical intervals are assigned against an independent processor calendar; these stages can overlap in the modeled timeline. Actual classical concurrency is validated separately in `raw/real_concurrency_validation.json`.", "", "The current proposed policy uses fewer resources than fixed FIFO, but its maximum evaluation-only error is higher. It therefore does not yet demonstrate a fair accuracy-comparable win. Any resource advantage must be assessed on an accuracy-matched subset or under equal resource budgets.", "", "The full strategy adaptations and their provenance are documented in `IMPLEMENTATION.md`. Qonductor, IBM workflow scheduling and Pollux are explicitly labeled adaptations because their original cloud/HPC or distributed-learning environments are not available here.", "", "## Limitations", "", "N2 is the largest workload in this run and remained below the 8 GiB process-RSS safeguard. Invalid configurations, orbital-occupation convergence and eigensolver residuals are recorded where the current addon API exposes them; unavailable values remain null. CPU timing is noisy for millisecond-scale calls. The model is not yet a production process scheduler, and real-concurrency validation covers two H2 jobs only.", "", "Plots are in `results/images/` and raw strategy timelines are in `results/raw/comparison.json`."]
    molecule_rows = defaultdict(list)
    for record in completed:
        for job in record["jobs"]:
            molecule_rows[job["job_id"].rsplit("-r", 1)[0]].append((record["scheduler"], job["requested_shots"], job["final_energy"]))
    report += ["", "## Molecule-wise resource table", "", "| Molecule | Strategy | Mean shots/job | Mean final estimated energy |", "|---|---|---:|---:|"]
    for molecule, rows in sorted(molecule_rows.items()):
        for strategy in sorted({row[0] for row in rows}):
            selected = [row for row in rows if row[0] == strategy]
            report.append(f"| {molecule} | {strategy} | {sum(row[1] for row in selected)/len(selected):.1f} | {sum(row[2] for row in selected)/len(selected):.9f} |")
    max_rss = max(obs["peak_rss_bytes"] for record in completed for obs in record["timeline"])
    report += ["", f"Maximum observed process RSS: {max_rss / 1024**2:.2f} MiB. This is below the configured 8 GiB safeguard; it is not a proof that larger workloads are safe.", "", "Plots are in `results/images/` and raw strategy timelines are in `results/raw/comparison.json`."]
    (OUT / "reports" / "RESULTS.md").write_text("\n".join(report) + "\n")

if __name__ == "__main__": main()
