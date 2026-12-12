"""Demand-driven sampling controller for the validated SQD experiment.

This module contains policy/state logic only.  It deliberately does not import
or receive a reference energy.  The numerical worker remains the single place
that prepares Hamiltonians, samples the molecular state and solves the selected
CI space; callers provide its measured result to :meth:`observe_solve`.
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
import math
import os
from typing import Iterable, Mapping, Sequence


MIN_CHUNK = 500
MAX_CHUNK = 10_000
MAX_SHOTS = 1_000_000
MAX_ITERATIONS = 30
MEMORY_LIMIT_BYTES = 8 * 1024**3
CPU_CHOICES = (1, 2, 4, 8, 16)


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(int(value), high))


def growth_factor(improvement_mha: float | None, initial: bool = False) -> float:
    """Return the specified DDS batch growth factor."""
    if initial or improvement_mha is None:
        return 1.5
    if improvement_mha >= 5.0:
        return 2.0
    if improvement_mha >= 1.0:
        return 1.5
    return 1.25


def adaptive_sampling_chunk(shortage: int, discovery_rate: float,
                            remaining_shots: int) -> int:
    """Compute a bounded additional sampling request.

    A zero/unknown rate intentionally maps to the minimum bounded probe rather
    than an unbounded request.  The caller applies the shot-budget cap.
    """
    if shortage <= 0 or remaining_shots <= 0:
        return 0
    estimate = math.ceil(shortage / max(discovery_rate, 0.000001))
    return min(remaining_shots, clamp(estimate, MIN_CHUNK, MAX_CHUNK))


@dataclass
class SamplePool:
    """Persistent prefix of a reproducible, already-generated sample stream."""

    stream: Sequence[object]
    valid: callable | None = None
    counts: Counter = field(default_factory=Counter)
    revealed: int = 0

    def reveal(self, requested: int) -> dict:
        requested = max(0, int(requested))
        end = min(len(self.stream), self.revealed + requested)
        chunk = self.stream[self.revealed:end]
        before = len(self.counts)
        for item in chunk:
            self.counts[self._key(item)] += 1
        self.revealed = end
        newly_discovered = len(self.counts) - before
        valid_count = sum(v for k, v in self.counts.items() if self._is_valid(k))
        # Validity is counted by configurations, not frequency.
        valid_unique = sum(1 for k in self.counts if self._is_valid(k))
        return {
            "requested_shots": requested,
            "actual_shots": len(chunk),
            "newly_discovered_unique_configurations": newly_discovered,
            "discovery_rate": newly_discovered / len(chunk) if chunk else 0.0,
            "cumulative_shots": self.revealed,
            "unique_configurations": len(self.counts),
            "unique_valid_configurations": valid_unique,
            "valid_sample_count": valid_count,
            "duplicate_ratio": 1.0 - len(self.counts) / self.revealed if self.revealed else 0.0,
        }

    def _key(self, item):
        try:
            return tuple(item.tolist())
        except AttributeError:
            try:
                return tuple(item)
            except TypeError:
                return item

    def _is_valid(self, item) -> bool:
        return True if self.valid is None else bool(self.valid(item))

    @property
    def unique_valid(self) -> int:
        return sum(1 for k in self.counts if self._is_valid(k))

    def selected_samples(self, batch_size: int) -> list:
        """Frequency ordered configurations, retaining deterministic ties."""
        valid = [(key, count, order) for order, (key, count) in enumerate(self.counts.items())
                 if self._is_valid(key)]
        valid.sort(key=lambda row: (-row[1], row[2]))
        return [key for key, _, _ in valid[:max(0, int(batch_size))]]


@dataclass
class CPUProfile:
    """Measured solver-time table keyed by determinant dimension and CPU count."""

    timings: Mapping[int, Mapping[int, float]] = field(default_factory=dict)

    def predict(self, dimension: int, processors: int) -> float | None:
        if not self.timings:
            return None
        p = min(CPU_CHOICES, key=lambda candidate: abs(candidate - processors))
        points = sorted((int(d), float(row[p])) for d, row in self.timings.items()
                        if p in row and float(row[p]) >= 0)
        if not points:
            return None
        if dimension <= points[0][0] or len(points) == 1:
            return points[0][1]
        if dimension >= points[-1][0]:
            return points[-1][1]
        for (d0, t0), (d1, t1) in zip(points, points[1:]):
            if d0 <= dimension <= d1:
                weight = (dimension - d0) / max(d1 - d0, 1)
                return t0 + weight * (t1 - t0)
        return points[-1][1]

    def choose(self, dimension: int, available_processors: int,
               max_processors: int = 16) -> tuple[int, float | None]:
        limit = max(1, min(int(available_processors), int(max_processors), os.cpu_count() or 1, 16))
        feasible = [p for p in CPU_CHOICES if p <= limit]
        scored = [(p, self.predict(dimension, p)) for p in feasible]
        scored = [(p, t) for p, t in scored if t is not None]
        if not scored:
            return 1, None
        return min(scored, key=lambda pt: pt[1] * (1.0 + 0.25 * pt[0]))


@dataclass
class DDSState:
    requested_shots: int = 0
    batch_size: int = 100
    processors: int = 1
    best_energy: float | None = None
    current_energy: float | None = None
    stagnation_count: int = 0
    sampling_saturation_count: int = 0
    selected_configurations: tuple = ()
    history: list[dict] = field(default_factory=list)
    termination_reason: str | None = None


class DDSController:
    """Reference-free DDS policy with configurable strategy ablations.

    ``adaptive_sampling`` and ``adaptive_batch`` are disabled for the basic
    ablations; ``adaptive_cpu`` selects from the measured profile.  The full
    controller enables all three.  No strategy changes the molecular solver.
    """

    def __init__(self, theoretical_configurations: int, *, alpha: float = 1.5,
                 max_shots: int = MAX_SHOTS, max_iterations: int = MAX_ITERATIONS,
                 memory_limit_bytes: int = MEMORY_LIMIT_BYTES,
                 adaptive_sampling: bool = True, adaptive_batch: bool = True,
                 adaptive_cpu: bool = True, initial_chunk: int = 1000):
        self.theoretical_configurations = max(0, int(theoretical_configurations))
        self.alpha = float(alpha)
        self.max_shots = min(MAX_SHOTS, max(0, int(max_shots)))
        self.max_iterations = min(MAX_ITERATIONS, max(1, int(max_iterations)))
        self.memory_limit_bytes = int(memory_limit_bytes)
        self.adaptive_sampling = adaptive_sampling
        self.adaptive_batch = adaptive_batch
        self.adaptive_cpu = adaptive_cpu
        self.initial_chunk = max(0, int(initial_chunk))
        self.state = DDSState(batch_size=min(100, self.theoretical_configurations))
        self.discovery_rates = deque(maxlen=3)

    def target_unique(self, batch_size: int) -> int:
        return min(math.ceil(self.alpha * batch_size), self.theoretical_configurations)

    def needs_sampling(self, pool: SamplePool, batch_size: int) -> int:
        return max(0, self.target_unique(batch_size) - pool.unique_valid)

    def sample_request(self, pool: SamplePool, *, initial: bool = False) -> int:
        remaining = self.max_shots - self.state.requested_shots
        if remaining <= 0:
            return 0
        shortage = self.needs_sampling(pool, self.state.batch_size)
        if shortage <= 0:
            return 0
        if initial or not self.adaptive_sampling:
            return min(remaining, self.initial_chunk)
        rate = (sum(rate * shots for rate, shots in self.discovery_rates) /
                max(sum(shots for _, shots in self.discovery_rates), 1)
                if self.discovery_rates else 0.0)
        return adaptive_sampling_chunk(shortage, rate, remaining)

    def record_sampling(self, observation: Mapping[str, float]) -> None:
        shots = int(observation.get("actual_shots", observation.get("additional_shots", 0)))
        new = int(observation.get("newly_discovered_unique_configurations", observation.get("new_unique", 0)))
        if shots:
            self.discovery_rates.append((new / shots, shots))
            if new / shots < 0.001:
                self.state.sampling_saturation_count += 1
            else:
                self.state.sampling_saturation_count = 0
        self.state.requested_shots += shots

    def next_batch(self, *, feasible_limit: int | None = None,
                   safe_dimension_limit: int | None = None) -> int:
        if not self.adaptive_batch:
            candidate = self.state.batch_size
        else:
            last = self.state.history[-1] if self.state.history else None
            factor = growth_factor(last.get("improvement_mha") if last else None,
                                   initial=last is None)
            candidate = math.ceil(factor * self.state.batch_size)
        limit = self.theoretical_configurations if feasible_limit is None else min(self.theoretical_configurations, int(feasible_limit))
        if safe_dimension_limit is not None:
            limit = min(limit, max(1, int(safe_dimension_limit)))
        if limit <= self.state.batch_size:
            return max(1, limit)
        return min(candidate, limit)

    def select_cpu(self, determinant_dimension: int, profile: CPUProfile,
                   available_processors: int) -> tuple[int, str]:
        if not self.adaptive_cpu:
            return 1, "fixed_cpu_one"
        processors, predicted = profile.choose(determinant_dimension, available_processors)
        reason = "profiled_cost_minimum" if predicted is not None else "conservative_cpu_fallback"
        return processors, reason

    def observe_solve(self, *, energy: float, converged: bool,
                      determinant_dimension: int, selected_count: int,
                      solver_seconds: float, processors: int,
                      peak_memory_bytes: int, pool: SamplePool,
                      reason: str = "classical_solve") -> dict:
        if peak_memory_bytes > self.memory_limit_bytes:
            self.state.termination_reason = "memory_limit"
        valid = bool(converged) and math.isfinite(float(energy))
        previous_best = self.state.best_energy
        improvement = 0.0 if previous_best is None else max(0.0, previous_best - energy)
        if valid and (previous_best is None or energy < previous_best):
            self.state.best_energy = float(energy)
        if valid:
            self.state.current_energy = float(energy)
        improvement_mha = improvement * 1000.0
        if previous_best is not None:
            self.state.stagnation_count = self.state.stagnation_count + 1 if improvement_mha < 0.1 else 0
        rho = selected_count / pool.unique_valid if pool.unique_valid else 0.0
        entry = {
            "iteration": len(self.state.history), "requested_shots": self.state.requested_shots,
            "unique_valid_configurations": pool.unique_valid,
            "selected_configurations": selected_count, "surplus": pool.unique_valid - selected_count,
            "pool_utilization": rho, "batch_size": self.state.batch_size,
            "determinant_dimension": int(determinant_dimension), "energy": float(energy) if valid else None,
            "best_energy": self.state.best_energy, "improvement_hartree": improvement,
            "improvement_mha": improvement_mha, "converged": valid,
            "processors": int(processors), "solver_seconds": float(solver_seconds),
            "processor_seconds": float(processors * solver_seconds),
            "peak_memory_bytes": int(peak_memory_bytes), "discovery_rate_last_three": self.discovery_rate_mean(),
            "classical_expansion_efficiency": None, "classical_resource_efficiency": (
                improvement / (processors * solver_seconds) if processors * solver_seconds > 0 else None),
            "decision_reason": reason,
        }
        if self.state.history:
            prior = self.state.history[-1]
            delta_d = determinant_dimension - prior["determinant_dimension"]
            same_pool = pool.revealed == prior["requested_shots"]
            if same_pool and delta_d > 0:
                entry["classical_expansion_efficiency"] = improvement / delta_d
        self.state.history.append(entry)
        if len(self.state.history) >= self.max_iterations and self.state.termination_reason is None:
            self.state.termination_reason = "iteration_budget_exhausted"
        return entry

    def discovery_rate_mean(self) -> float:
        if not self.discovery_rates:
            return 0.0
        return sum(rate * shots for rate, shots in self.discovery_rates) / sum(shots for _, shots in self.discovery_rates)

    def diagnostic_required(self) -> bool:
        return self.state.stagnation_count >= 3

    def finish_reason(self, pool: SamplePool) -> str | None:
        if self.state.termination_reason:
            return self.state.termination_reason
        if pool.unique_valid >= self.theoretical_configurations:
            return "configuration_space_exhausted"
        if self.state.requested_shots >= self.max_shots:
            return "shot_budget_exhausted"
        if self.state.sampling_saturation_count >= 3:
            return "estimated_convergence" if self.state.stagnation_count >= 3 else None
        if not self.needs_sampling(pool, self.state.batch_size) and self.state.stagnation_count >= 3:
            return "estimated_convergence"
        return None

