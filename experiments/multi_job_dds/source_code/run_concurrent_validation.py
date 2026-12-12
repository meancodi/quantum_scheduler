from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
import numpy as np

from experiments.demand_driven_sampling.source_code.shared.sampling import SamplePool
from experiments.demand_driven_sampling.source_code.shared.worker_adapter import WorkerAdapter


ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "experiments" / "multi_job_dds" / "results" / "multi_job_dds_v1" / "raw" / "concurrent_validation"
WORKER = ROOT / "experiments" / "chemistry_marginal_progress" / "source_code" / "validated" / "worker.py"
PREPARED = ROOT / "experiments" / "demand_driven_sampling" / "results" / "raw" / "preparation_suite" / "checkpoints"
FOCUSED_RUNS = ROOT / "experiments" / "demand_driven_sampling" / "results" / "baseline_comparison_focused_v1" / "raw" / "benchmark" / "runs"


def find_trace(name):
    candidates = []
    for path in FOCUSED_RUNS.glob("*.json"):
        try:
            record = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        identity = record.get("identity", {})
        if (identity.get("workload") == name and int(identity.get("seed", -1)) == 7
                and identity.get("strategy") == "dds_full"
                and identity.get("scenario") == "primary_10us"):
            for row in record.get("history", []):
                if row.get("converged") and row.get("selected_count"):
                    candidates.append((row, record, path))
    if not candidates:
        raise FileNotFoundError(f"no compatible DDS trace for {name}")
    return min(candidates, key=lambda item: (int(item[0].get("cumulative_shots", 10**9)),
                                              int(item[0].get("determinant_dimension", 10**9))))


def reconstruct_subspace(name, root):
    row, record, source = find_trace(name)
    cache = PREPARED / name
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    ne = tuple(map(int, runtime["nelec"]))
    pool = SamplePool(lambda sample: (
        sum(sample[:n]) == ne[0] and sum(sample[n:]) == ne[1]
    ))
    shots = int(row["cumulative_shots"])
    samples = np.load(cache / "samples_7.npy", mmap_mode="r")[:shots]
    pool.ingest(samples, shots)
    adapter = WorkerAdapter(
        cache, root / "adapter", 7, 8 * 1024**3,
        run_tag=f"multi_job_dds_concurrent_validation_{name}",
        timing_repetition_id="actual_concurrent",
    )
    subspace = adapter.build_subspace(pool, int(row["selected_count"]))
    if subspace is None or subspace.signature_hash != row["subspace_signature"]:
        raise RuntimeError(
            f"could not reconstruct compatible subspace for {name}: "
            f"expected {row['subspace_signature']}"
        )
    return adapter, subspace, row, record, source


def execute(job, root, tag):
    adapter, subspace, source_row, source_record, source_path = job
    directory = root / tag / source_record["identity"]["workload"]
    directory.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    result = adapter.solve(subspace, 2, fresh_retry=True)
    return {
        "status": result.status,
        "workload": source_record["identity"]["workload"],
        "wall_seconds": time.perf_counter() - start,
        "peak_aggregate_rss_bytes": result.peak_memory_bytes,
        "energy": result.energy if result.converged else None,
        "converged": result.converged,
        "solver_seconds": result.solver_seconds,
        "processors": result.processors,
        "source_trace": str(source_path),
        "source_subspace_signature": source_row["subspace_signature"],
        "determinant_dimension": subspace.dimension,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = {name: reconstruct_subspace(name, OUT / "prepared")
            for name in ("hf_sto", "h12_sto")}
    isolated = []
    for name in ("hf_sto", "h12_sto"):
        isolated.append(execute(jobs[name], OUT, "isolated"))
    concurrent_tasks = []
    for name in ("hf_sto", "h12_sto"):
        concurrent_tasks.append(jobs[name])
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        concurrent = list(pool.map(lambda job: execute(job, OUT, "concurrent"), concurrent_tasks))
    result = {
        "status": "completed" if all(row["status"] == "completed" for row in isolated + concurrent) else "failed",
        "isolated_wall_seconds": {row["workload"]: row["wall_seconds"] for row in isolated},
        "concurrent_wall_seconds": time.perf_counter() - started,
        "concurrent_results": concurrent,
        "isolated_results": isolated,
        "contention_slowdown": {
            row["workload"]: row["wall_seconds"] / isolated_wall
            for row in concurrent
            for isolated_wall in [next(
                x["wall_seconds"] for x in isolated
                if x["workload"] == row["workload"]
            )]
        },
        "resource_limit_bytes": 8 * 1024**3,
        "worker_source": str(WORKER),
        "note": "Actual concurrent validated-worker subprocesses; quantum execution remains modeled in the scheduling experiment.",
    }
    (OUT / "concurrent_validation.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({"status": result["status"], "concurrent_wall_seconds": result["concurrent_wall_seconds"], "contention_slowdown": result["contention_slowdown"]}, indent=2))


if __name__ == "__main__":
    main()
