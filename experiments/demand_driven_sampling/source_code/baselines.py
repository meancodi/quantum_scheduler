"""Intra-workload fixed-allocation comparison baselines.

The runtime runners in this module receive only an allocation/configuration.
Development-reference data is used by the offline stage-allocation selector,
never by the execution policy itself.
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .shared.config import DDSConfig
from .shared.cpu_profile import choose_processors
from .shared.sampling import DiscoveryHistory, SamplePool, SampleProvider
from .shared.state import RunState, SolveResult, observe_solve
from .shared.subspace import find_feasible_subspace


@dataclass(frozen=True)
class FixedAllocation:
    shots: int
    batch: int
    processors: int


class BaselineRunner:
    """Common execution interface and resource accounting for all baselines."""

    def __init__(self, provider, worker, theoretical_configurations, config,
                 is_valid=lambda sample: True, cpu_profile=None,
                 available_processors=16):
        self.provider = provider
        self.worker = worker
        self.theoretical_configurations = int(theoretical_configurations)
        self.config = config
        self.available_processors = int(available_processors)
        self.cpu_profile = cpu_profile
        self.pool = SamplePool(is_valid)
        self.discovery = DiscoveryHistory(config)
        self.state = RunState(requested_batch=min(config.initial_batch,
                                                  self.theoretical_configurations))
        self.events = []
        self.selection_seconds = 0.0
        self.controller_seconds = 0.0
        self.sample_ingestion_seconds = 0.0
        self.other_execution_seconds = 0.0

    @property
    def remaining_shots(self):
        return min(self.config.max_shots - self.pool.total_shots,
                   self.provider.remaining)

    @property
    def remaining_solves(self):
        return self.config.max_iterations - self.state.solve_count

    def sample(self, shots, reason):
        n = min(int(shots), self.remaining_shots)
        if n <= 0:
            return None
        samples = self.provider.request(n)
        started = time.perf_counter()
        observation = self.pool.ingest(samples, n)
        self.discovery.update(observation)
        self.sample_ingestion_seconds += time.perf_counter() - started
        self.state.quantum_submissions += 1
        self.events.append({"event": "sampling", "reason": reason,
                            **vars(observation)})
        return observation

    def build_candidate(self, batch, previous=None):
        started = time.perf_counter()
        candidate = find_feasible_subspace(
            batch, self.pool, previous,
            self.worker.build_subspace, self.worker.memory_feasible
        )
        self.selection_seconds += time.perf_counter() - started
        if candidate is None and getattr(self.worker, "last_preflight_reason", None):
            self.events.append({
                "event": "subspace_preflight_rejected",
                "reason": self.worker.last_preflight_reason,
                "requested_batch": int(batch),
            })
        return candidate

    def _processors(self, candidate, requested=None):
        if requested is not None:
            return min(int(requested), self.available_processors)
        if self.cpu_profile is None:
            return 1
        return choose_processors(
            candidate.dimension, self.cpu_profile,
            self.available_processors, self.config,
            active_orbitals=getattr(self.worker, "n", None),
            hamiltonian_fingerprint=getattr(
                self.worker, "hamiltonian_fingerprint", None
            ),
            subspace_signature=candidate.signature_hash,
        )

    def solve_candidate(self, candidate, reason, processors):
        if candidate is None or self.remaining_solves <= 0:
            return None
        if not self.worker.memory_feasible(candidate):
            self.events.append({"event": "solve_skipped", "reason": "memory_limit",
                                "dimension": candidate.dimension})
            return None
        started = time.perf_counter()
        try:
            result = self.worker.solve(candidate, processors, self.pool)
        except Exception as exc:
            result = SolveResult(
                float("nan"), False, None, processors, 0,
                worker_wall_seconds=time.perf_counter() - started,
                status="failed", error=repr(exc)
            )
            self.events.append({"event": "solve_failed", "reason": repr(exc),
                                "dimension": candidate.dimension,
                                "processors": processors})
        row = observe_solve(
            self.state, result, candidate, self.pool, self.discovery,
            self.config, reason
        )
        row.setdefault("cumulative_resource_snapshot", {}).update({
            "selection_seconds": self.selection_seconds,
            "controller_seconds": self.controller_seconds,
            "sample_ingestion_seconds": self.sample_ingestion_seconds,
            "modeled_quantum_seconds": (
                self.pool.total_shots * 10e-6
                + self.state.quantum_submissions * .02
            ),
        })
        row["baseline_processors_requested"] = processors
        return row

    def finish(self, reason):
        self.state.termination_reason = reason
        self.events.append({"event": "termination", "reason": reason})
        return self.state


class TunedFixedAllocationRunner(BaselineRunner):
    def __init__(self, *args, allocation: FixedAllocation, **kwargs):
        super().__init__(*args, **kwargs)
        self.allocation = allocation

    def run(self):
        self.sample(self.allocation.shots, "fixed_allocation_sampling")
        candidate = self.build_candidate(self.allocation.batch)
        if candidate is None:
            return self.finish("no_feasible_expansion")
        self.state.requested_batch = self.allocation.batch
        self.solve_candidate(candidate, "fixed_allocation_solve",
                             self.allocation.processors)
        return self.finish("completed" if self.state.solve_count else "solver_failure")


class StageBalancedAllocationRunner(TunedFixedAllocationRunner):
    pass


class CPUAdaptiveFixedSamplingRunner(BaselineRunner):
    """All shots are visible before the first solve; only the pool expands."""

    def run(self):
        self.sample(self.config.max_shots, "cpu_adaptive_fixed_sampling")
        batch = 100
        previous = None
        while self.remaining_solves > 0:
            candidate = self.build_candidate(batch, previous)
            if candidate is None:
                return self.finish("no_feasible_expansion")
            if candidate.signature in self.state.solved_signatures:
                previous_count = previous.selected_count if previous else 0
                expansion = None
                for requested in (
                    previous_count + 1,
                    math.ceil(previous_count * 1.25),
                    math.ceil(previous_count * 1.5),
                    math.ceil(previous_count * 2),
                    self.pool.unique_valid,
                ):
                    requested = min(int(requested), self.pool.unique_valid)
                    if requested <= previous_count:
                        continue
                    probe = self.build_candidate(requested, previous)
                    if (probe is not None and probe.contains(previous)
                            and probe.dimension > previous.dimension
                            and probe.signature not in self.state.solved_signatures):
                        expansion = (requested, probe)
                        break
                if expansion is None:
                    return self.finish("configuration_space_exhausted")
                batch, candidate = expansion
                self.state.requested_batch = batch
                processors = self._processors(candidate)
                row = self.solve_candidate(candidate, "cpu_adaptive_nested_expansion",
                                            processors)
                if row is None or not row["converged"]:
                    return self.finish("solver_failure")
                previous = candidate
                continue
            self.state.requested_batch = batch
            processors = self._processors(candidate)
            row = self.solve_candidate(candidate, "cpu_adaptive_nested_expansion",
                                        processors)
            if row is None or not row["converged"]:
                return self.finish("solver_failure")
            previous = candidate
            current_count = candidate.selected_count
            next_batch = min(
                self.pool.unique_valid,
                max(current_count + 1, math.ceil(current_count * 1.5))
            )
            if next_batch <= current_count:
                return self.finish("configuration_space_exhausted")
            batch = next_batch
        return self.finish("iteration_budget_exhausted")


def select_stage_balanced_allocation(workload, accuracy_requirement_ha=1e-3,
                                     time_per_shot=10e-6,
                                     submission_overhead=0.02,
                                     characterization_path=None,
                                     cpu_profile=None):
    """Offline development-data allocation selection.

    Only the returned fixed allocation is supplied to the runtime runner.
    """
    if characterization_path is None:
        root = Path(__file__).resolve().parents[1]
        characterization_path = root / "results" / "reports" / "SQD_CLASSICAL_CHARACTERIZATION.json"
    rows = json.loads(Path(characterization_path).read_text())
    candidates = [
        row for row in rows
        if row.get("name") == workload
        and row.get("status") == "completed"
        and not row.get("reused_measurement")
        and row.get("converged")
        and row.get("reference_error_ha") is not None
        and float(row["reference_error_ha"]) <= accuracy_requirement_ha
    ]
    if not candidates:
        raise RuntimeError(f"no development allocation satisfies {workload} accuracy")
    scored = []
    for row in candidates:
        quantum = float(row["requested_shots"]) * time_per_shot + submission_overhead
        classical = float(row.get("solver_seconds") or row.get("worker_wall_seconds") or 0.0)
        imbalance = abs(math.log(max(quantum, 1e-9)) -
                        math.log(max(classical, 1e-9)))
        completion = quantum + classical
        scored.append((imbalance, completion, int(row["requested_shots"]),
                       int(row["requested_batch"]), row))
    _, _, shots, batch, selected = min(scored)
    # The development characterization currently provides one-processor
    # allocation records; the selected allocation therefore retains that
    # measured processor count.
    processors = int(selected.get("processors") or 1)
    return {
        "workload": workload,
        "shots": shots,
        "batch": batch,
        "processors": processors,
        "determinant_dimension": int(selected["determinant_dimension"]),
        "reference_error_ha": float(selected["reference_error_ha"]),
        "quantum_time": shots * time_per_shot + submission_overhead,
        "classical_time": float(selected.get("solver_seconds") or selected.get("worker_wall_seconds") or 0.0),
        "imbalance": min(scored)[0],
        "selection_source": "development_characterization_only",
    }

