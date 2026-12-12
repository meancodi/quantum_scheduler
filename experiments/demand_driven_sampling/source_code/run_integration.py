from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np

from .shared.config import DDSConfig
from .shared.resources import calculate_resources
from .shared.runner import DDSRunner
from .shared.sampling import SampleProvider
from .shared.worker_adapter import CPUProfileTable, WorkerAdapter


ROOT = Path(__file__).resolve().parents[3]
VALIDATED = ROOT / "experiments" / "chemistry_marginal_progress" / "results" / "validated_v2"
OUT = Path(__file__).resolve().parents[1] / "results"


def variants():
    base = DDSConfig()
    return {
        "dds_basic": replace(base, adaptive_sampling=False, adaptive_batch=False, adaptive_cpu=False),
        "dds_sampling": replace(base, adaptive_sampling=True, adaptive_batch=False, adaptive_cpu=False),
        "dds_batch": replace(base, adaptive_sampling=True, adaptive_batch=True, adaptive_cpu=False),
        "dds_full": base,
    }


def load_profile():
    path = OUT / "raw" / "cpu_scaling" / "cpu_profile.json"
    if path.exists():
        payload = json.loads(path.read_text())
        return CPUProfileTable(
            profiles=payload.get("profiles", []),
            neighbor_count=payload.get("neighbor_count", 3),
        )
    path = OUT / "raw" / "cpu_profile.json"
    if not path.exists():
        return CPUProfileTable()
    rows = json.loads(path.read_text()).get("rows", [])
    table = {}
    for row in rows:
        table.setdefault(int(row["dimension"]), {})[int(row["processors"])] = float(row["median_solver_seconds"])
    return CPUProfileTable(table)


def cache_for(name):
    prepared = OUT / "raw" / "preparation" / "cache" / name
    if (prepared / "runtime.npz").exists():
        return prepared
    return VALIDATED / "checkpoints" / name


def run_one(name, variant, seed=7):
    cache = cache_for(name)
    stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"]); na, nb = map(int, runtime["nelec"])
    theoretical = math.comb(n, na) * math.comb(n, nb)
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    output = OUT / "raw" / variant
    adapter = WorkerAdapter(cache, output, seed, DDSConfig().memory_limit_bytes)
    runner = DDSRunner(SampleProvider(stream), adapter, theoretical, variants()[variant],
                       cpu_profile=load_profile(), available_processors=16, is_valid=is_valid)
    state = runner.run()
    resources = calculate_resources(state, runner.pool.total_shots, 10e-6, .02,
                                    runner.selection_seconds, runner.controller_seconds,
                                    sample_ingestion_seconds=runner.sample_ingestion_seconds,
                                    other_execution_seconds=0.0)
    record = {"name": name, "variant": variant, "seed": seed, "history": state.history,
              "events": runner.events, "resources": resources,
              "termination_reason": state.termination_reason,
              "reference_location": str(cache / "evaluation.json")}
    report = OUT / "reports" / f"{name}_{variant}_{seed}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(record, indent=2, allow_nan=False))
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--names", nargs="*", default=["h2_sto"])
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    completed = []
    for name in args.names:
        cache = cache_for(name)
        if not (cache / f"samples_{args.seed}.npy").exists():
            print(json.dumps({"name": name, "status": "skipped", "reason": "validated checkpoint unavailable"}))
            continue
        for variant in variants():
            row = run_one(name, variant, args.seed)
            completed.append({"name": name, "variant": variant, "solves": len(row["history"]),
                              "shots": row["resources"]["requested_shots"],
                              "termination": row["termination_reason"]})
            print(json.dumps(completed[-1]), flush=True)
    # Keep a resumable aggregate across separate molecule invocations.
    aggregate = []
    for path in sorted((OUT / "reports").glob("*_dds_*.json")):
        try:
            row = json.loads(path.read_text())
            aggregate.append({"name": row["name"], "variant": row["variant"], "seed": row["seed"],
                              "solves": len(row["history"]), "shots": row["resources"]["requested_shots"],
                              "termination": row["termination_reason"]})
        except (OSError, KeyError, json.JSONDecodeError):
            pass
    (OUT / "reports" / "integration_summary.json").write_text(json.dumps(aggregate, indent=2))


if __name__ == "__main__":
    main()
