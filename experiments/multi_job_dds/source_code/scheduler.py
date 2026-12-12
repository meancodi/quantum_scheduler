from __future__ import annotations

import math
from dataclasses import dataclass, field

from .replay import ReplayAction, THRESHOLDS_HA, JobTrace


PROCESSOR_CAPACITY = 8
MEMORY_CAPACITY_BYTES = 8 * 1024**3


@dataclass
class JobState:
    trace: JobTrace
    arrival_seconds: float
    order: int
    action_index: int = 0
    ready_seconds: float = 0.0
    completion_seconds: float | None = None
    first_execution_seconds: float | None = None
    quantum_wait_seconds: float = 0.0
    classical_wait_seconds: float = 0.0
    observed_gain_mha: float | None = None
    observed_discovery_rate: float | None = None
    observed_dimension: int = 0
    records: list[dict] = field(default_factory=list)

    @property
    def done(self):
        return self.action_index >= len(self.trace.actions)

    @property
    def action(self) -> ReplayAction | None:
        return None if self.done else self.trace.actions[self.action_index]


@dataclass
class Interval:
    start: float
    end: float
    processors: int
    memory_bytes: int
    job_id: str


class MultiJobScheduler:
    """Discrete-event scheduler over compatible isolated DDS traces.

    Numerical durations are measured worker wall times from the source trace;
    quantum durations are modeled. No source trace is described as concurrent
    execution.
    """

    def __init__(self, strategy: str, processor_capacity=PROCESSOR_CAPACITY,
                 memory_capacity_bytes=MEMORY_CAPACITY_BYTES):
        self.strategy = strategy
        self.processor_capacity = int(processor_capacity)
        self.memory_capacity_bytes = int(memory_capacity_bytes)
        self.quantum_intervals: list[tuple[float, float]] = []
        self.classical_intervals: list[Interval] = []
        self.quantum_available = 0.0
        self.clock = 0.0
        self.round_robin_cursor = 0
        self.decisions = []

    def _ready(self, jobs):
        candidates = [job for job in jobs if not job.done
                      and job.arrival_seconds <= self.clock
                      and job.ready_seconds <= self.clock]
        if candidates:
            return candidates
        unfinished = [job for job in jobs if not job.done]
        if not unfinished:
            return []
        self.clock = min(max(job.arrival_seconds, job.ready_seconds)
                         for job in unfinished)
        return [job for job in unfinished
                if job.arrival_seconds <= self.clock
                and job.ready_seconds <= self.clock]

    @staticmethod
    def _fifo(candidates):
        return min(candidates, key=lambda job: (job.arrival_seconds,
                                                 job.ready_seconds, job.order))

    def _choose(self, candidates):
        if self.strategy in {"fixed_fifo", "cpu_adaptive", "dds_fifo"}:
            return self._fifo(candidates), "fifo_ready_arrival_order"
        if self.strategy == "dds_fair":
            ordered = sorted(candidates, key=lambda job: job.order)
            for offset in range(len(ordered)):
                index = (self.round_robin_cursor + offset) % len(ordered)
                candidate = ordered[index]
                self.round_robin_cursor = (index + 1) % max(len(ordered), 1)
                return candidate, "round_robin_work_conserving"
        if self.strategy == "stage_balanced":
            def balance(job):
                action = job.action
                ratio = (action.quantum_seconds + 1e-9) / max(
                    action.classical_seconds * max(action.processors, 1), 1e-9
                )
                return (abs(math.log(ratio)), job.ready_seconds, job.order)
            return min(candidates, key=balance), "minimum_quantum_classical_stage_imbalance"
        if self.strategy == "dds_cmp":
            values = []
            for job in candidates:
                action = job.action
                gain = max(job.observed_gain_mha or 0.0, 0.0) / 5.0
                discovery = min(1.0, max(job.observed_discovery_rate or 0.0, 0.0) * 1000.0)
                progress = 0.5 * min(1.0, gain) + 0.5 * discovery
                cost = action.quantum_seconds + action.processors * max(action.classical_seconds, 1e-9)
                wait_age = max(0.0, self.clock - max(job.arrival_seconds, job.ready_seconds))
                values.append((job, progress, cost, wait_age))
            p_values = [v[1] for v in values]
            c_values = [v[2] for v in values]
            p_min, p_max = min(p_values), max(p_values)
            c_min, c_max = min(c_values), max(c_values)
            scored = []
            for job, progress, cost, wait_age in values:
                p_norm = ((progress - p_min) / (p_max - p_min)
                          if p_max > p_min else 0.0)
                c_norm = ((cost - c_min) / (c_max - c_min)
                          if c_max > c_min else 0.0)
                # Equal normalized progress/cost terms follow CMP convention.
                # Waiting age is an explicit starvation guard, not a hidden
                # workload oracle or reference-energy term.
                aging = min(1.0, wait_age / max(c_max, 1e-9))
                score = p_norm - c_norm + aging
                scored.append((score, job, {
                    "progress": progress, "cost": cost,
                    "progress_normalized": p_norm,
                    "cost_normalized": c_norm, "aging": aging,
                }))
            score, job, detail = max(scored, key=lambda item: (
                item[0], -item[1].order
            ))
            return job, "cmp_normalized_progress_minus_cost_plus_aging", {
                "selected_score": score, "candidate_scores": [
                    {"job_id": item[1].trace.job_id, **item[2], "score": item[0]}
                    for item in scored
                ],
            }
        raise ValueError(f"unknown scheduler strategy: {self.strategy}")

    def _memory_and_processors_available(self, start, processors, memory):
        active = [row for row in self.classical_intervals
                  if row.start <= start < row.end]
        used_processors = sum(row.processors for row in active)
        used_memory = sum(row.memory_bytes for row in active)
        return (used_processors + processors <= self.processor_capacity
                and used_memory + memory <= self.memory_capacity_bytes)

    def _classical_start(self, earliest, processors, memory):
        candidate = earliest
        while not self._memory_and_processors_available(candidate, processors, memory):
            ends = [row.end for row in self.classical_intervals if row.end > candidate]
            if not ends:
                raise RuntimeError("resource admission deadlock")
            candidate = min(ends)
        return candidate

    def run(self, traces: list[JobTrace], arrivals=None):
        arrivals = arrivals or [0.0] * len(traces)
        jobs = [JobState(trace, float(arrivals[index]), index,
                         ready_seconds=float(arrivals[index]))
                for index, trace in enumerate(traces)]
        while not all(job.done for job in jobs):
            candidates = self._ready(jobs)
            chosen = self._choose(candidates)
            if len(chosen) == 2:
                job, reason = chosen
                detail = {}
            else:
                job, reason, detail = chosen
            action = job.action
            assert action is not None
            ready = max(job.arrival_seconds, job.ready_seconds)
            quantum_start = max(ready, self.quantum_available)
            quantum_end = quantum_start + action.quantum_seconds
            if action.quantum_seconds:
                self.quantum_intervals.append((quantum_start, quantum_end))
            self.quantum_available = quantum_end
            classical_earliest = quantum_end
            classical_start = self._classical_start(
                classical_earliest, action.processors, action.peak_memory_bytes
            )
            classical_end = classical_start + action.classical_seconds
            self.classical_intervals.append(Interval(
                classical_start, classical_end, action.processors,
                action.peak_memory_bytes, job.trace.job_id,
            ))
            if job.first_execution_seconds is None:
                job.first_execution_seconds = classical_start
            job.quantum_wait_seconds += max(0.0, quantum_start - ready)
            job.classical_wait_seconds += max(0.0, classical_start - quantum_end)
            job.records.append({
                "job_id": job.trace.job_id, "workload": job.trace.workload,
                "seed": job.trace.seed, "strategy": self.strategy,
                "action_index": action.index,
                "arrival_seconds": job.arrival_seconds,
                "ready_seconds": ready,
                "quantum_start_seconds": quantum_start,
                "quantum_end_seconds": quantum_end,
                "classical_start_seconds": classical_start,
                "classical_end_seconds": classical_end,
                "quantum_wait_seconds": max(0.0, quantum_start - ready),
                "classical_wait_seconds": max(0.0, classical_start - quantum_end),
                "quantum_shots": action.quantum_shots,
                "quantum_submissions": action.quantum_submissions,
                "quantum_seconds": action.quantum_seconds,
                "classical_seconds": action.classical_seconds,
                "solver_seconds": action.solver_seconds,
                "processors": action.processors,
                "peak_memory_bytes": action.peak_memory_bytes,
                "cumulative_shots": action.cumulative_shots,
                "cumulative_processor_seconds": action.cumulative_processor_seconds,
                "cumulative_quantum_seconds": action.cumulative_quantum_seconds,
                "energy": action.energy, "converged": action.converged,
                "selected_count": action.selected_count,
                "determinant_dimension": action.determinant_dimension,
                "discovery_rate": action.discovery_rate,
                "gain_mha": action.gain_mha,
                "decision_reason": reason,
                "decision_detail": detail,
            })
            job.action_index += 1
            job.ready_seconds = classical_end
            job.observed_gain_mha = action.gain_mha
            job.observed_discovery_rate = action.discovery_rate
            job.observed_dimension = action.determinant_dimension
            if job.done:
                job.completion_seconds = classical_end
            self.clock = max(self.clock, quantum_end, classical_end)
            self.decisions.append(job.records[-1])
        return self._result(jobs)

    def _result(self, jobs):
        makespan = max((job.completion_seconds or 0.0 for job in jobs), default=0.0)
        quantum_busy = self._union_length(self.quantum_intervals)
        processor_seconds = sum(
            row.processors * (row.end - row.start) for row in self.classical_intervals
        )
        memory_peak = self._peak_memory()
        results = []
        for job in jobs:
            thresholds = {}
            processor_hours = 0.0
            quantum_shots = 0
            quantum_seconds = 0.0
            threshold_rows = []
            for row in job.records:
                processor_hours = row["cumulative_processor_seconds"] / 3600.0
                quantum_shots = row["cumulative_shots"]
                quantum_seconds = row["cumulative_quantum_seconds"]
                if row["converged"] and row["energy"] is not None:
                    error = abs(row["energy"] - job.trace.reference_energy)
                    for threshold in THRESHOLDS_HA:
                        key = str(threshold)
                        if key not in thresholds and error <= threshold:
                            thresholds[key] = {
                                "status": "successful",
                                "time_seconds": row["classical_end_seconds"] - job.arrival_seconds,
                                "shots": quantum_shots,
                                "processor_hours": processor_hours,
                                "quantum_seconds": quantum_seconds,
                                "action_index": row["action_index"],
                            }
                    threshold_rows.append((row, error))
            for threshold in THRESHOLDS_HA:
                thresholds.setdefault(str(threshold), {"status": "censored"})
            final_error = (abs(job.records[-1]["energy"] - job.trace.reference_energy)
                           if job.records and job.records[-1]["energy"] is not None else None)
            results.append({
                "job_id": job.trace.job_id, "workload": job.trace.workload,
                "seed": job.trace.seed, "strategy": self.strategy,
                "arrival_seconds": job.arrival_seconds,
                "first_execution_seconds": job.first_execution_seconds,
                "completion_seconds": job.completion_seconds,
                "response_seconds": ((job.completion_seconds or 0.0)
                                     - job.arrival_seconds),
                "quantum_queue_wait_seconds": job.quantum_wait_seconds,
                "classical_resource_wait_seconds": job.classical_wait_seconds,
                "measured_classical_seconds": sum(
                    row["classical_seconds"] for row in job.records
                ),
                "modeled_quantum_seconds": quantum_seconds,
                "requested_quantum_shots": quantum_shots,
                "allocated_processor_hours": processor_hours,
                "peak_memory_bytes": max(
                    (row["peak_memory_bytes"] for row in job.records), default=0
                ),
                "final_energy_error_ha": final_error,
                "best_energy_error_ha": min(
                    (error for _, error in threshold_rows), default=final_error
                ),
                "reference_energy": job.trace.reference_energy,
                "termination_reason": "replay_trace_completed",
                "reference_exact": job.trace.reference_exact,
                "reference_method": job.trace.reference_method,
                "thresholds": thresholds,
                "history": job.records,
                "trace_provenance": {
                    "source_path": job.trace.source_path,
                    "source_strategy": job.trace.source_strategy,
                    "policy_hash": job.trace.policy_hash,
                    "worker_source_hash": job.trace.worker_source_hash,
                    "manifest_hash": job.trace.manifest_hash,
                    "replay_model": "measured_isolated_worker_wall_time_plus_modeled_quantum_and_queue_time",
                },
            })
        return {
            "strategy": self.strategy,
            "makespan_seconds": makespan,
            "mean_job_completion_seconds": (
                sum(row["response_seconds"] for row in results) / len(results)
                if results else 0.0
            ),
            "median_job_completion_seconds": (
                sorted(row["response_seconds"] for row in results)[len(results)//2]
                if results else 0.0
            ),
            "maximum_job_completion_seconds": max(
                (row["response_seconds"] for row in results), default=0.0
            ),
            "total_requested_quantum_shots": sum(
                row["requested_quantum_shots"] for row in results
            ),
            "total_allocated_processor_hours": sum(
                row["allocated_processor_hours"] for row in results
            ),
            "quantum_resource_utilization": quantum_busy / makespan if makespan else 0.0,
            "classical_processor_utilization": (
                processor_seconds / (self.processor_capacity * makespan)
                if makespan else 0.0
            ),
            "peak_aggregate_memory_bytes": memory_peak,
            "quantum_queue_idle_seconds": max(0.0, makespan - quantum_busy),
            "classical_resource_idle_processor_seconds": max(
                0.0, self.processor_capacity * makespan - processor_seconds
            ),
            "total_numerical_solves": sum(len(row["history"]) for row in results),
            "completed_jobs": sum(row["completion_seconds"] is not None for row in results),
            "chemical_accuracy_jobs": sum(
                row["thresholds"][str(THRESHOLDS_HA[0])]["status"] == "successful"
                for row in results
            ),
            "decisions": self.decisions,
            "jobs": results,
            "quantum_intervals": self.quantum_intervals,
            "classical_intervals": [vars(row) for row in self.classical_intervals],
        }

    def _peak_memory(self):
        points = []
        for row in self.classical_intervals:
            points.append((row.start, row.memory_bytes))
            points.append((row.end, -row.memory_bytes))
        total = peak = 0
        for _, delta in sorted(points, key=lambda point: (point[0], point[1])):
            total += delta
            peak = max(peak, total)
        return peak

    @staticmethod
    def _union_length(intervals):
        total = 0.0
        current = None
        for start, end in sorted(intervals):
            if current is None:
                current = [start, end]
            elif start <= current[1]:
                current[1] = max(current[1], end)
            else:
                total += current[1] - current[0]
                current = [start, end]
        if current is not None:
            total += current[1] - current[0]
        return total
