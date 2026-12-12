"""Actual-worker smoke runs for the three intra-workload baselines."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .baselines import (
    CPUAdaptiveFixedSamplingRunner,
    FixedAllocation,
    StageBalancedAllocationRunner,
    TunedFixedAllocationRunner,
    select_stage_balanced_allocation,
)
from .prepare_workload_suite import CHECKPOINTS, OUT
from .run_integration import load_profile
from .shared.config import DDSConfig
from .shared.sampling import SampleProvider
from .shared.worker_adapter import WorkerAdapter


WORKLOADS = ("h2o_sto", "lih_sto", "h8_sto")
SMOKE_ROOT = OUT / "raw" / "baseline_smoke"


def run_one(name, baseline, runner_type, config, cpu_profile=None,
            allocation=None):
    cache = CHECKPOINTS / name
    stream = np.load(cache / "samples_7.npy", mmap_mode="r")
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    na, nb = map(int, runtime["nelec"])
    theoretical = math.comb(n, na) * math.comb(n, nb)
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    provider = SampleProvider(stream)
    worker = WorkerAdapter(cache, SMOKE_ROOT / baseline, 7, DDSConfig().memory_limit_bytes,
                           run_tag=f"baseline_smoke_{name}_{baseline}")
    runner_kwargs = {"is_valid": is_valid, "cpu_profile": cpu_profile}
    if allocation is not None:
        runner_kwargs["allocation"] = allocation
    runner = runner_type(provider, worker, theoretical, config, **runner_kwargs)
    state = runner.run()
    record = {
        "name": name,
        "baseline": baseline,
        "seed": 7,
        "history": state.history,
        "events": runner.events,
        "termination_reason": state.termination_reason,
        "quantum_submissions": state.quantum_submissions,
        "actual_worker_solves": sum(
            1 for row in state.history if row.get("status") == "completed"
        ),
        "resource_schema": "shared_observe_solve_v2",
    }
    return record


def main():
    base = DDSConfig()
    profile = load_profile()
    outputs = []
    allocations = {}
    for name in WORKLOADS:
        stage = select_stage_balanced_allocation(name)
        allocations[name] = stage
        configs = {
            "tuned_fixed_allocation": (
                TunedFixedAllocationRunner,
                base,
                FixedAllocation(1_000_000, 100, 1),
            ),
            "stage_balanced": (
                StageBalancedAllocationRunner,
                base,
                FixedAllocation(stage["shots"], stage["batch"], stage["processors"]),
            ),
            "cpu_adaptive_fixed_sampling": (
                CPUAdaptiveFixedSamplingRunner,
                base,
                None,
            ),
        }
        for baseline, (runner_type, config, allocation) in configs.items():
            if allocation is not None:
                record = run_one(name, baseline, runner_type, config,
                                 cpu_profile=profile, allocation=allocation)
                record["allocation"] = vars(allocation)
            else:
                record = run_one(name, baseline, runner_type, config,
                                 cpu_profile=profile)
                record["allocation"] = {"shots": config.max_shots,
                                         "initial_batch": 100,
                                         "batch_growth": 1.5}
            outputs.append(record)
            print(json.dumps({
                "name": name, "baseline": baseline,
                "solves": record["actual_worker_solves"],
                "shots": record["history"][-1]["cumulative_shots"] if record["history"] else 0,
                "termination": record["termination_reason"],
            }), flush=True)
    report = {"workloads": WORKLOADS, "seed": 7,
              "development_stage_allocations": allocations, "records": outputs}
    (SMOKE_ROOT / "baseline_smoke.json").parent.mkdir(parents=True, exist_ok=True)
    (SMOKE_ROOT / "baseline_smoke.json").write_text(json.dumps(report, indent=2))
    (OUT / "reports" / "BASELINE_IMPLEMENTATION.md").write_text(
        "# Intra-workload DDS baselines\n\n"
        "Implemented tuned fixed allocation, stage-balanced allocation, and CPU-adaptive fixed sampling.\n\n"
        "Stage-balanced choices are selected offline from development characterization records using logarithmic stage imbalance with completion-time tie-breaking. Runtime policies receive only the selected allocation; references are not runtime inputs.\n\n"
        "Smoke workloads: H2O/STO-3G, LiH/STO-3G, H8/STO-3G, seed 7. All records use the shared history and cumulative resource snapshot schema.\n"
    )


if __name__ == "__main__":
    main()
