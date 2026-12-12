from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
FOCUSED_RESULTS = Path(os.environ.get(
    "DDS_FOCUSED_RESULTS",
    str(ROOT / "experiments" / "demand_driven_sampling" / "results"
        / "baseline_comparison_focused_v1"),
))
RUNS = FOCUSED_RESULTS / "raw" / "benchmark" / "runs"
WORKLOADS = ("hf_sto", "n2_stretched_sto", "c2h2_sto", "h12_sto")
SEEDS = (7, 11)
THRESHOLDS_HA = (0.0016, 0.005, 0.010)
TRACE_STRATEGIES = {
    "fixed_fifo": "tuned_fixed_allocation",
    "stage_balanced": "stage_balanced_allocation",
    "cpu_adaptive": "cpu_adaptive_fixed_sampling",
    "dds_fifo": "dds_full",
    "dds_fair": "dds_full",
    "dds_cmp": "dds_full",
    "dds_full": "dds_full",
}


@dataclass(frozen=True)
class ReplayAction:
    index: int
    quantum_shots: int
    quantum_submissions: int
    quantum_seconds: float
    processors: int
    classical_seconds: float
    solver_seconds: float | None
    peak_memory_bytes: int
    cumulative_shots: int
    cumulative_processor_seconds: float
    cumulative_quantum_seconds: float
    energy: float | None
    converged: bool
    selected_count: int
    determinant_dimension: int
    discovery_rate: float | None
    gain_mha: float | None
    decision_reason: str | None


@dataclass
class JobTrace:
    job_id: str
    workload: str
    seed: int
    strategy: str
    source_strategy: str
    reference_energy: float
    reference_method: str
    reference_exact: bool
    source_path: str
    policy_hash: str
    worker_source_hash: str
    manifest_hash: str
    actions: list[ReplayAction]


def _records():
    result = {}
    for path in sorted(RUNS.glob("*.json")):
        try:
            record = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        identity = record.get("identity", {})
        if identity.get("scenario") != "primary_10us":
            continue
        key = (identity.get("workload"), int(identity.get("seed", -1)),
               identity.get("strategy"))
        if key not in result or result[key].get("execution_status") != "completed":
            result[key] = record
    return result


def load_trace(workload: str, seed: int, strategy: str) -> JobTrace:
    source_strategy = TRACE_STRATEGIES[strategy]
    key = (workload, int(seed), source_strategy)
    records = _records()
    if key not in records:
        raise FileNotFoundError(f"missing compatible replay record: {key}")
    record = records[key]
    if record.get("execution_status") != "completed":
        raise RuntimeError(f"replay record is not completed: {key}")
    identity = record["identity"]
    reference = record["reference_evaluation"]
    events = record.get("events", [])
    actions = []
    previous_shots = 0
    previous_submissions = 0
    previous_processor_seconds = 0.0
    previous_quantum_seconds = 0.0
    for index, row in enumerate(record.get("history", []), start=1):
        cumulative_shots = int(row.get("cumulative_shots", previous_shots))
        cumulative_submissions = int(
            row.get("cumulative_resource_snapshot", {}).get(
                "quantum_submissions", previous_submissions
            )
        )
        # Sampling events are the authoritative shot/submission increments;
        # post-solve diagnostics are deliberately not replayed as a solve.
        sampled = [event for event in events
                   if event.get("event") == "sampling"
                   and previous_shots < int(event.get("total_shots", 0)) <= cumulative_shots]
        quantum_shots = sum(int(event.get("requested_shots", 0)) for event in sampled)
        quantum_submissions = len(sampled)
        if quantum_shots != cumulative_shots - previous_shots:
            quantum_shots = cumulative_shots - previous_shots
        if quantum_submissions != cumulative_submissions - previous_submissions:
            quantum_submissions = max(0, cumulative_submissions - previous_submissions)
        quantum_seconds = quantum_shots * 10e-6 + quantum_submissions * 0.02
        processor_seconds = float(row.get("worker_processor_seconds") or 0.0)
        actions.append(ReplayAction(
            index=index,
            quantum_shots=quantum_shots,
            quantum_submissions=quantum_submissions,
            quantum_seconds=quantum_seconds,
            processors=max(1, int(row.get("processors", 1))),
            classical_seconds=float(row.get("worker_wall_seconds") or
                                   row.get("solver_seconds") or 0.0),
            solver_seconds=(float(row["solver_seconds"])
                            if row.get("solver_seconds") is not None else None),
            peak_memory_bytes=int(row.get("peak_memory_bytes") or 0),
            cumulative_shots=cumulative_shots,
            cumulative_processor_seconds=previous_processor_seconds + processor_seconds,
            cumulative_quantum_seconds=previous_quantum_seconds + quantum_seconds,
            energy=(float(row["energy"]) if row.get("energy") is not None else None),
            converged=bool(row.get("converged", False)),
            selected_count=int(row.get("selected_count", 0)),
            determinant_dimension=int(row.get("determinant_dimension", 0)),
            discovery_rate=(float(row["discovery_rate"])
                            if row.get("discovery_rate") is not None else None),
            gain_mha=(float(row["gain_mha"]) if row.get("gain_mha") is not None else None),
            decision_reason=row.get("decision_reason"),
        ))
        previous_shots = cumulative_shots
        previous_submissions = cumulative_submissions
        previous_processor_seconds += processor_seconds
        previous_quantum_seconds += quantum_seconds
    return JobTrace(
        job_id=f"{workload}:{seed}", workload=workload, seed=int(seed),
        strategy=strategy, source_strategy=source_strategy,
        reference_energy=float(reference["reference_energy"]),
        reference_method=str(reference.get("reference_method")),
        reference_exact=bool(reference.get("reference_exact", False)),
        source_path=str(next(
            path for path, record in ((str(path), json.loads(path.read_text()))
                                      for path in sorted(RUNS.glob("*.json")))
            if record.get("identity") == identity
        )),
        policy_hash=identity["policy_hash"],
        worker_source_hash=identity["worker_source_hash"],
        manifest_hash=identity["manifest_hash"],
        actions=actions,
    )


def load_group(workloads, seed, strategy):
    return [load_trace(workload, seed, strategy) for workload in workloads]
