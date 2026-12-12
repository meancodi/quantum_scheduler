"""Run focused development smoke tests for the three new baseline policies."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .literature_baselines import (
    IBMWorkflowInspiredRunner,
    PolluxInspiredRunner,
    QonductorInspiredRunner,
)
from .prepare_workload_suite import CHECKPOINTS, OUT
from .shared.config import DDSConfig
from .shared.sampling import SampleProvider
from .shared.worker_adapter import WorkerAdapter


POLICIES = (QonductorInspiredRunner, IBMWorkflowInspiredRunner,
            PolluxInspiredRunner)
WORKLOADS = ("h2_sto", "h8_sto", "h10_sto")
SEED = 7
ROOT = OUT / "baseline_comparison_v1"


def run_one(workload, policy_type):
    cache = CHECKPOINTS / workload
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    na, nb = map(int, runtime["nelec"])
    theoretical = math.comb(n, na) * math.comb(n, nb)
    stream = np.load(cache / f"samples_{SEED}.npy", mmap_mode="r")
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    config = DDSConfig(max_shots=10000, max_iterations=4, initial_shots=1000,
                       initial_batch=100, min_chunk=500, max_chunk=5000)
    tag = f"baseline_smoke_tuned_{policy_type.__name__}_{workload}_{SEED}"
    worker = WorkerAdapter(cache, ROOT / "raw" / "worker_smoke_tuned" / policy_type.__name__,
                           SEED, config.memory_limit_bytes, run_tag=tag)
    runner = policy_type(SampleProvider(stream), worker, theoretical, config,
                         is_valid=is_valid, available_processors=16)
    state = runner.run()
    return {
        "workload": workload, "seed": SEED,
        "strategy": policy_type.__name__,
        "termination_reason": state.termination_reason,
        "history": state.history, "events": runner.events,
        "requested_shots": runner.pool.total_shots,
        "quantum_submissions": state.quantum_submissions,
        "classical_solves": state.solve_count,
        "peak_memory_bytes": state.peak_memory_bytes,
        "selection_seconds": runner.selection_seconds,
        "controller_seconds": runner.controller_seconds,
        "sample_ingestion_seconds": runner.sample_ingestion_seconds,
        "reference_energy_exposed_to_runner": False,
    }


def main():
    rows = [run_one(workload, policy)
            for workload in WORKLOADS for policy in POLICIES]
    path = ROOT / "raw" / "baseline_smoke_tuned.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=2, allow_nan=False))
    print(json.dumps({"smoke_runs": len(rows),
                      "terminations": sorted({r["termination_reason"] for r in rows})},
                     indent=2))


if __name__ == "__main__":
    main()
