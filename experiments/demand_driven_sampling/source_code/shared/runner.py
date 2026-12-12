from __future__ import annotations

import math
import time

from .config import DDSConfig
from .cpu_profile import choose_processors
from .decisions import next_batch_size, next_sampling_chunk, target_unique
from .sampling import DiscoveryHistory, SamplePool, SampleProvider
from .state import RunState, observe_solve
from .subspace import find_feasible_subspace


class DDSRunner:
    def __init__(self, provider: SampleProvider, worker, theoretical_configurations,
                 config: DDSConfig, cpu_profile=None, available_processors=16,
                 is_valid=lambda sample: True):
        self.provider = provider
        self.worker = worker
        self.config = config
        self.theoretical_configurations = int(theoretical_configurations)
        self.available_processors = int(available_processors)
        self.pool = SamplePool(is_valid)
        self.discovery = DiscoveryHistory(config)
        self.state = RunState(requested_batch=min(config.initial_batch, self.theoretical_configurations))
        self.cpu_profile = cpu_profile or _EmptyProfile()
        self.events = []
        self.selection_seconds = 0.0
        self.controller_seconds = 0.0

    @property
    def remaining_shots(self):
        return min(self.config.max_shots - self.pool.total_shots, self.provider.remaining)

    @property
    def remaining_solves(self):
        return self.config.max_iterations - self.state.solve_count

    def sample(self, n, reason):
        n = min(int(n), self.remaining_shots)
        if n <= 0:
            return None
        samples = self.provider.request(n)
        observation = self.pool.ingest(samples, n)
        self.discovery.update(observation)
        self.state.quantum_submissions += 1
        self.events.append({"event": "sampling", "reason": reason, **vars(observation)})
        return observation

    def fill_pool(self, requested_batch):
        target = target_unique(requested_batch, self.theoretical_configurations, self.config.alpha)
        while self.pool.unique_valid < target and self.remaining_shots > 0 and not self.discovery.saturated:
            shortage = target - self.pool.unique_valid
            n = next_sampling_chunk(shortage, self.discovery.weighted_rate, self.remaining_shots, self.config)
            if n <= 0:
                break
            self.sample(n, "insufficient_sample_pool")

    def build_candidate(self, requested_batch):
        started = time.perf_counter()
        candidate = find_feasible_subspace(requested_batch, self.pool, self.state.previous_subspace,
                                           self.worker.build_subspace, self.worker.memory_feasible)
        self.selection_seconds += time.perf_counter() - started
        return candidate

    def is_new_subspace(self, candidate):
        return candidate is not None and candidate.signature not in self.state.solved_signatures

    def solve_candidate(self, candidate, reason, initial=False):
        if self.remaining_solves <= 0 or not self.is_new_subspace(candidate):
            return None
        if not self.worker.memory_feasible(candidate):
            self.events.append({"event": "solve_skipped", "reason": "memory_limit",
                                "dimension": candidate.dimension})
            return None
        processors = 1 if initial else choose_processors(candidate.dimension, self.cpu_profile,
                                                         self.available_processors, self.config)
        started = time.perf_counter()
        try:
            result = self.worker.solve(candidate, processors, self.pool)
        except Exception as exc:
            self.events.append({"event": "solve_failed", "reason": repr(exc),
                                "dimension": candidate.dimension, "processors": processors})
            self.state.termination_reason = "solver_failure"
            return None
        self.controller_seconds += time.perf_counter() - started - result.solver_seconds
        return observe_solve(self.state, result, candidate, self.pool, self.discovery,
                             self.config, reason)

    def diagnostic_probes(self):
        before = self.state.best_energy
        if before is None or self.state.previous_subspace is None:
            self.state.termination_reason = "solver_failure"
            return False
        results = []
        current = self.state.previous_subspace.selected_count
        probe_batch = min(self.pool.unique_valid, max(current + 1, math.ceil(current * 1.25)))
        candidate = self.build_candidate(probe_batch)
        if self.is_new_subspace(candidate):
            self.state.requested_batch = probe_batch
            row = self.solve_candidate(candidate, "diagnostic_existing_pool")
            if row is not None:
                results.append(row)
        else:
            self.events.append({"event": "probe_skipped", "probe": "existing_pool", "reason": "no_new_feasible_subspace"})
        if self.state.termination_reason:
            return False
        if self.state.best_energy is not None and (before - self.state.best_energy) * 1000 >= self.config.negligible_progress_mha:
            self.state.stagnation_count = 0
            self.events.append({"event": "probe_resume", "reason": "existing_pool_improvement"})
            return True
        if self.remaining_shots > 0 and self.remaining_solves > 0 and self.pool.unique_valid < self.theoretical_configurations:
            self.sample(self.config.diagnostic_shots, "diagnostic_fresh_sampling")
            probe_batch = min(self.pool.unique_valid, max(current + 1, math.ceil(current * 1.25)))
            candidate = self.build_candidate(probe_batch)
            if self.is_new_subspace(candidate):
                self.state.requested_batch = probe_batch
                row = self.solve_candidate(candidate, "diagnostic_fresh_pool")
                if row is not None:
                    results.append(row)
            else:
                self.events.append({"event": "probe_skipped", "probe": "fresh_pool", "reason": "no_new_feasible_subspace"})
        if self.state.termination_reason:
            return False
        improvement = (before - self.state.best_energy) * 1000 if self.state.best_energy is not None else 0
        if improvement >= self.config.negligible_progress_mha:
            self.state.stagnation_count = 0
            return True
        if len(results) == 2 and all(row["converged"] for row in results):
            self.state.termination_reason = "estimated_convergence"
        elif self.remaining_solves <= 0:
            self.state.termination_reason = "iteration_budget_exhausted"
        elif self.remaining_shots <= 0:
            self.state.termination_reason = "shot_budget_exhausted"
        elif self.pool.unique_valid >= self.theoretical_configurations:
            self.state.termination_reason = "configuration_space_exhausted"
        else:
            self.state.termination_reason = "no_feasible_expansion"
        return False

    def run(self):
        started = time.perf_counter()
        self.sample(self.config.initial_shots, "initial_sampling")
        self.fill_pool(self.state.requested_batch)
        candidate = self.build_candidate(self.state.requested_batch)
        if candidate is None:
            self.state.termination_reason = "no_feasible_expansion"
            return self.state
        self.solve_candidate(candidate, "initial_classical_solve", initial=True)
        while self.state.termination_reason is None:
            if self.remaining_solves <= 0:
                self.state.termination_reason = "iteration_budget_exhausted"
                break
            if self.state.stagnation_count >= self.config.stagnation_window:
                if not self.diagnostic_probes():
                    break
                continue
            current = self.state.previous_subspace.selected_count if self.state.previous_subspace else self.state.requested_batch
            self.state.requested_batch = next_batch_size(current, self.state.last_gain_mha,
                                                         self.theoretical_configurations, self.config)
            self.fill_pool(self.state.requested_batch)
            candidate = self.build_candidate(self.state.requested_batch)
            if not self.is_new_subspace(candidate):
                if self.pool.unique_valid >= self.theoretical_configurations:
                    self.state.termination_reason = "configuration_space_exhausted"
                    break
                if self.remaining_shots <= 0:
                    self.state.termination_reason = "shot_budget_exhausted"
                    break
                if not self.diagnostic_probes():
                    break
                continue
            self.solve_candidate(candidate, "normal_subspace_expansion")
        self.events.append({"event": "termination", "reason": self.state.termination_reason,
                            "elapsed_seconds": time.perf_counter() - started})
        return self.state


class _EmptyProfile:
    def predict(self, dimension, processors):
        return None
