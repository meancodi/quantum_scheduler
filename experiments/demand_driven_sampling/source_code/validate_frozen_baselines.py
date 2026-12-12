"""Fresh development workload-seed validation of corrected baseline choices."""
from __future__ import annotations

import json
import math
from dataclasses import replace

import numpy as np

from .baselines import CPUAdaptiveFixedSamplingRunner, FixedAllocation, StageBalancedAllocationRunner, TunedFixedAllocationRunner
from .prepare_workload_suite import CHECKPOINTS, OUT
from .run_integration import load_profile
from .shared.config import DDSConfig
from .shared.sampling import SampleProvider
from .shared.worker_adapter import WorkerAdapter


WORKLOADS = (
    "h2_sto", "lih_sto", "lih_stretched_sto", "beh2_sto", "h2o_sto",
    "co_sto", "co_stretched_sto", "h8_sto", "h10_sto",
)
def frozen_scenarios():
    policy = json.loads((OUT / "raw" / "frozen_policy.json").read_text())
    fixed = policy["fixed_allocation"]
    scenarios = {
        "fixed": FixedAllocation(
            int(fixed["shots"]), int(fixed["batch"]), int(fixed["processors"])
        )
    }
    for label, key in (("stage_1us", "1e-06"),
                       ("stage_10us", "1e-05"),
                       ("stage_100us", "0.0001")):
        selected = policy["stage_balanced_scenarios"][key]["selected"]
        scenarios[label] = FixedAllocation(
            int(selected["shots"]), int(selected["batch"]),
            int(selected["processors"])
        )
    return scenarios


def run_one(name, seed, label, allocation, profile):
    cache = CHECKPOINTS / name
    stream = np.load(cache / f"samples_{seed}.npy", mmap_mode="r")
    runtime = np.load(cache / "runtime.npz")
    n = int(runtime["norb"])
    na, nb = map(int, runtime["nelec"])
    theoretical = math.comb(n, na) * math.comb(n, nb)
    is_valid = lambda sample: sum(sample[:n]) == nb and sum(sample[n:]) == na
    cpu_shots = json.loads((OUT / "raw" / "frozen_policy.json").read_text())[
        "cpu_adaptive_fixed_sampling"
    ]["shots"]
    config = replace(DDSConfig(), max_shots=allocation.shots if allocation else cpu_shots)
    worker = WorkerAdapter(cache, OUT / "raw" / "baseline_validation_v2" / label,
                           seed, config.memory_limit_bytes,
                           run_tag=f"baseline_validation_v2_{label}_{name}_{seed}")
    provider = SampleProvider(stream)
    if label.startswith("stage"):
        runner_type = StageBalancedAllocationRunner
    elif label == "fixed":
        runner_type = TunedFixedAllocationRunner
    else:
        runner_type = CPUAdaptiveFixedSamplingRunner
    kwargs = {"is_valid": is_valid, "cpu_profile": profile}
    if allocation is not None:
        kwargs["allocation"] = allocation
    runner = runner_type(provider, worker, theoretical, config, **kwargs)
    state = runner.run()
    return {
        "workload": name, "seed": seed, "baseline": label,
        "history": state.history, "events": runner.events,
        "termination_reason": state.termination_reason,
        "numerical_solves": sum(1 for h in state.history if h.get("status") == "completed"),
        "resource_accounting": {
            "shots": runner.pool.total_shots,
            "submissions": state.quantum_submissions,
            "worker_wall_seconds": state.total_worker_wall_seconds,
            "worker_processor_hours": state.total_worker_processor_seconds / 3600,
            "selection_seconds": runner.selection_seconds,
            "sample_ingestion_seconds": runner.sample_ingestion_seconds,
        },
    }


def main():
    profile = load_profile()
    rows = []
    for label, allocation in list(frozen_scenarios().items()) + [("cpu_adaptive", None)]:
        for name in WORKLOADS:
            for seed in (7, 11):
                row = run_one(name, seed, label, allocation, profile)
                rows.append(row)
                print(json.dumps({"baseline": label, "workload": name, "seed": seed,
                                  "solves": row["numerical_solves"],
                                  "termination": row["termination_reason"]}), flush=True)
    path = OUT / "raw" / "baseline_validation_v3.json"
    path.write_text(json.dumps(rows, indent=2, allow_nan=False))
    print(json.dumps({"records": len(rows), "output": str(path),
                      "failures": sum(r["termination_reason"] == "solver_failure" for r in rows)}))


if __name__ == "__main__":
    main()
