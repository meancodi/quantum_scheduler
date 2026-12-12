"""Defensible single-workload adaptations of three scheduling baselines.

These policies share the DDS sample provider, validity checks, explicit
subspace worker, memory preflight, and resource accounting.  They do not use
reference energies at runtime.  They are adaptations because the cited
systems target cloud/QPU contention, workflow managers, or competing DL jobs;
this experiment has one isolated SQD job.
"""
from __future__ import annotations

import math
import time

from .baselines import BaselineRunner


class _AdaptiveRunner(BaselineRunner):
    """Small common helpers; policy decisions remain in subclasses."""

    def _timed(self, fn):
        started = time.perf_counter()
        try:
            return fn()
        finally:
            self.controller_seconds += time.perf_counter() - started

    def _larger_nested(self, previous):
        if previous is None:
            return None
        current = previous.selected_count
        for requested in (current + 1, math.ceil(current * 1.25),
                          math.ceil(current * 1.5), math.ceil(current * 2),
                          self.pool.unique_valid):
            requested = min(int(requested), self.pool.unique_valid)
            if requested <= current:
                continue
            candidate = self.build_candidate(requested, previous)
            if (candidate is not None and candidate.contains(previous)
                    and candidate.dimension > previous.dimension
                    and candidate.signature not in self.state.solved_signatures):
                return candidate
        return None

    def _sampling_can_help(self, previous):
        """Whether unseen valid samples can still enlarge the determinant space."""
        if previous is None:
            return self.remaining_shots > 0
        if previous.dimension >= self.theoretical_configurations:
            return False
        return (self.remaining_shots > 0
                and self.pool.unique_valid < self.theoretical_configurations)

    def _solve(self, candidate, reason, processors):
        row = self.solve_candidate(candidate, reason, processors)
        if row is None or not row.get("converged"):
            return None
        return row


class QonductorInspiredRunner(_AdaptiveRunner):
    """Resource-estimator adaptation for one isolated hybrid SQD workflow.

    Qonductor's cloud scheduler balances heterogeneous quantum/classical
    resources and QoS.  With no QPU fleet or competing jobs here, this policy
    estimates the next quantum slice and measured classical wall time, then
    chooses whether to expose more samples or expand the current subspace.
    """

    policy_name = "qonductor_inspired_allocation"
    quantum_chunk = 5000
    expansion_factor = 1.25

    def run(self):
        self.sample(self.config.initial_shots, "qonductor_quantum_stage")
        previous = None
        batch = min(100, max(1, self.pool.unique_valid))
        while self.remaining_solves > 0:
            candidate = self.build_candidate(batch, previous)
            if candidate is None:
                if self._sampling_can_help(previous):
                    self.sample(min(self.config.max_chunk,
                                   max(self.config.min_chunk, self.quantum_chunk)),
                                "qonductor_resource_estimator_sampling")
                    continue
                return self.finish("configuration_space_exhausted")
            if candidate.signature in self.state.solved_signatures:
                candidate = self._larger_nested(previous)
                if candidate is None:
                    if self._sampling_can_help(previous):
                        self.sample(min(self.config.max_chunk,
                                       max(self.config.min_chunk, self.quantum_chunk)),
                                    "qonductor_resource_estimator_sampling")
                        continue
                    return self.finish("configuration_space_exhausted")
            processors = self._processors(candidate)
            row = self._solve(candidate, "qonductor_resource_estimator", processors)
            if row is None:
                return self.finish("solver_failure")
            previous = candidate
            batch = max(batch + 1, math.ceil(candidate.selected_count * self.expansion_factor))
            estimated_classical = max(float(row.get("worker_wall_seconds") or 0.0), 1e-6)
            quantum_slice = min(self.config.max_chunk,
                                max(self.config.min_chunk, batch)) * 10e-6 + .02
            if quantum_slice <= estimated_classical and self._sampling_can_help(previous):
                self.sample(min(self.remaining_shots,
                                max(self.config.min_chunk, self.quantum_chunk)),
                            "qonductor_quantum_stage")
        return self.finish("iteration_budget_exhausted")


class IBMWorkflowInspiredRunner(_AdaptiveRunner):
    """Single-job workflow-stage adaptation of the IBM SQD example.

    The original setting coordinates dependent quantum and HPC stages.  The
    isolated adaptation preserves that dependency: each numerical stage is
    preceded by a bounded quantum sample stage, and the next stage cannot be
    scheduled until the prior worker completes.  Queue topology and competing
    workflow effects are outside this benchmark.
    """

    policy_name = "ibm_sqd_workflow_inspired"
    quantum_stage_shots = 5000
    batch_growth = 1.5
    classical_processors = 1

    def run(self):
        self.sample(self.config.initial_shots, "ibm_quantum_stage")
        previous = None
        batch = min(100, max(1, self.pool.unique_valid))
        while self.remaining_solves > 0:
            # Quantum stage: keep a fixed dependency-aware stage slice.
            if self.pool.unique_valid <= (previous.selected_count if previous else 0):
                if self._sampling_can_help(previous):
                    self.sample(min(self.config.max_chunk,
                                   max(self.config.min_chunk, self.quantum_stage_shots)),
                                "ibm_quantum_stage")
                else:
                    candidate = self._larger_nested(previous)
                    if candidate is None:
                        return self.finish("configuration_space_exhausted")
            candidate = self.build_candidate(batch, previous)
            if candidate is None or candidate.signature in self.state.solved_signatures:
                expanded = self._larger_nested(previous)
                if expanded is not None:
                    candidate = expanded
                elif self._sampling_can_help(previous):
                    self.sample(min(self.config.max_chunk,
                                   max(self.config.min_chunk, self.quantum_stage_shots)),
                                "ibm_quantum_stage")
                    continue
                else:
                    return self.finish("configuration_space_exhausted")
            processors = min(self.available_processors, self.classical_processors)
            row = self._solve(candidate, "ibm_dependent_classical_stage", processors)
            if row is None:
                return self.finish("solver_failure")
            previous = candidate
            batch = max(batch + 1, math.ceil(candidate.selected_count * self.batch_growth))
            if self._sampling_can_help(previous):
                self.sample(min(self.config.max_chunk,
                               max(self.config.min_chunk, self.quantum_stage_shots)),
                            "ibm_quantum_stage")
        return self.finish("iteration_budget_exhausted")


class PolluxInspiredRunner(_AdaptiveRunner):
    """Goodput-inspired adaptation for a single SQD job.

    Pollux jointly adapts per-job resources and training parameters to improve
    cluster goodput while enforcing fairness.  Here, observed discovery plus
    converged energy improvement is used as a local useful-progress signal;
    there is no competing-job fairness term and no training batch/learning-rate
    reconfiguration.  This is therefore explicitly inspired, not a Pollux
    reproduction.
    """

    policy_name = "pollux_progress_inspired"
    sample_chunk = 5000
    max_processors = 2

    def run(self):
        self.sample(self.config.initial_shots, "pollux_pilot_sampling")
        previous = None
        batch = min(100, max(1, self.pool.unique_valid))
        last_progress = 0.0
        last_cost = 1e-6
        while self.remaining_solves > 0:
            discovery = float(self.discovery.weighted_rate or 0.0)
            actions = []
            for shots, requested_batch, processors, name in (
                (0, max(batch + 1, math.ceil(batch * 1.5)), 1, "expand"),
                (min(self.config.max_chunk, max(self.config.min_chunk, self.sample_chunk)),
                 batch, 1, "sample"),
                (min(self.config.max_chunk, max(self.config.min_chunk, self.sample_chunk)),
                 batch, min(self.max_processors, self.available_processors), "reallocate_cpu"),
            ):
                expected_discovery = discovery * shots / max(self.theoretical_configurations, 1)
                expected_progress = expected_discovery + (last_progress if shots == 0 else .5 * last_progress)
                cost = shots * 10e-6 + (1 if shots else 0) * .02 + processors * max(last_cost, 1e-6)
                actions.append((expected_progress / max(cost, 1e-9), shots,
                                requested_batch, processors, name))
            decision_started = time.perf_counter()
            _, shots, requested_batch, processors, action = max(actions, key=lambda x: x[0])
            self.controller_seconds += time.perf_counter() - decision_started
            if shots and self._sampling_can_help(previous):
                self.sample(shots, "pollux_progress_sampling")
            candidate = self.build_candidate(requested_batch, previous)
            if candidate is None or candidate.signature in self.state.solved_signatures:
                candidate = self._larger_nested(previous)
            if candidate is None:
                if self._sampling_can_help(previous):
                    self.sample(min(self.config.max_chunk,
                                   max(self.config.min_chunk, self.sample_chunk)),
                                "pollux_progress_sampling")
                    continue
                return self.finish("configuration_space_exhausted")
            row = self._solve(candidate, "pollux_goodput_resource_choice", processors)
            if row is None:
                return self.finish("solver_failure")
            previous = candidate
            last_progress = max(float(row.get("gain_mha") or 0.0), 0.0) / 1000.0
            last_cost = max(float(row.get("worker_wall_seconds") or 0.0), 1e-6)
            batch = max(batch + 1, math.ceil(candidate.selected_count * 1.5))
        return self.finish("iteration_budget_exhausted")
