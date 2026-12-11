from __future__ import annotations

from dataclasses import dataclass, field, replace
from collections import Counter
import math
from pathlib import Path
import sys
import psutil

# Reuse the SQD implementation from the completed workload experiment.
SHARED = Path(__file__).resolve().parents[3] / "experiments" / "sqd_demo" / "source_code"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

from shared.measure import measure_call, thread_limit
from shared.quantum_sampler import prepare_circuit, sample
from shared.sqd import SQDExecution


@dataclass(frozen=True)
class Action:
    name: str
    additional_shots: int
    batch_size: int
    processors: int


@dataclass
class Job:
    job_id: str
    data: object
    seed: int
    max_rounds: int = 8
    arrival_seconds: float = 0.0
    circuit: object | None = None
    execution: SQDExecution | None = None
    history: list[dict] = field(default_factory=list)
    requested_shots: int = 0
    modeled_quantum_seconds: float = 0.0
    processor_seconds: float = 0.0
    waiting_seconds: float = 0.0
    termination_reason: str | None = None
    ready_seconds: float = 0.0


class Scheduler:
    name = "base"

    def __init__(self, total_processors=4, quantum_seconds_per_shot=0.0005, memory_gb=8,
                 min_iterations=2, marginal_unique_floor=0.001, energy_tolerance=1e-8):
        self.total_processors = total_processors
        self.quantum_seconds_per_shot = quantum_seconds_per_shot
        self.memory_gb = memory_gb
        self.memory_limit_bytes = memory_gb * 1024**3
        self.min_iterations = min_iterations
        self.marginal_unique_floor = marginal_unique_floor
        self.energy_tolerance = energy_tolerance

    def choose(self, job: Job, available_processors: int) -> Action:
        raise NotImplementedError

    def run(self, jobs: list[Job]) -> dict:
        clock = 0.0
        quantum_available = 0.0
        processor_free = [0.0] * self.total_processors
        pending = list(jobs)
        timeline = []
        for job in jobs:
            job.circuit = prepare_circuit(2 * job.data.n_orbitals, job.seed)
            job.execution = SQDExecution(job.data)
        while pending:
            pending.sort(key=lambda item: (item.ready_seconds, item.arrival_seconds, item.job_id))
            job = pending.pop(0)
            available = sum(t <= job.ready_seconds for t in processor_free)
            available = max(1, available)
            action = self.choose(job, available)
            action = replace(action, processors=max(1, min(action.processors, self.total_processors)))
            ready = max(job.ready_seconds, job.arrival_seconds)
            if action.additional_shots:
                samples, simulator_seconds = sample(job.circuit, action.additional_shots, job.seed + len(job.history))
                job.execution.add_samples(samples)
                job.requested_shots += action.additional_shots
                quantum_seconds = action.additional_shots * self.quantum_seconds_per_shot
                quantum_start = max(ready, quantum_available)
                quantum_end = quantum_start + quantum_seconds
                quantum_available = quantum_end
            else:
                simulator_seconds = 0.0
                quantum_seconds = 0.0
                quantum_start = quantum_end = ready
            with thread_limit(action.processors):
                result, measurement = measure_call(lambda: job.execution.run(action.batch_size, job.seed + len(job.history)))
            if measurement["peak_rss_bytes"] > self.memory_limit_bytes:
                raise MemoryError(f"aggregate process RSS exceeded configured {self.memory_gb} GiB limit")
            classical_seconds = result.seconds
            classical_start = max(ready, quantum_end)
            while sum(t <= classical_start for t in processor_free) < action.processors:
                classical_start = min(t for t in processor_free if t > classical_start)
            selected = sorted(range(self.total_processors), key=lambda index: processor_free[index])[:action.processors]
            classical_end = classical_start + classical_seconds
            for index in selected:
                processor_free[index] = classical_end
            job.modeled_quantum_seconds += quantum_seconds
            job.processor_seconds += action.processors * classical_seconds
            job.waiting_seconds += max(0.0, classical_start - ready)
            previous_energy = job.history[-1]["energy"] if job.history else None
            samples = job.execution.pool.samples
            n = job.data.n_orbitals
            valid_mask = (samples[:, :n].sum(axis=1) == job.data.n_alpha) & (samples[:, n:].sum(axis=1) == job.data.n_beta)
            valid_samples = samples[valid_mask]
            valid_counts = Counter(map(tuple, valid_samples.tolist()))
            previous_unique = job.history[-1]["unique"] if job.history else 0
            new_unique = result.unique - previous_unique
            all_counts = Counter(map(tuple, samples.tolist()))
            singleton_count = sum(count == 1 for count in all_counts.values())
            entropy = -sum((count / len(samples)) * math.log(count / len(samples)) for count in all_counts.values()) if len(samples) else 0.0
            max_configs = math.comb(n, job.data.n_alpha) * math.comb(n, job.data.n_beta)
            decision = getattr(job, "_last_decision", getattr(job, "_last_utilities", {}))
            energy_scale = max(abs(result.energy), 1.0)
            actual_progress = 0.5 * (new_unique / max(max_configs, 1)) + 0.5 * abs(observation_energy_gain := (0.0 if previous_energy is None else previous_energy - result.energy)) / energy_scale
            selected_prediction = decision.get("selected_prediction", {}) if isinstance(decision, dict) else {}
            observation = {
                "job_id": job.job_id, "round": len(job.history), "action": action.name,
                "additional_shots": action.additional_shots, "batch_size": action.batch_size,
                "processors": action.processors, "start_seconds": quantum_start,
                "quantum_start_seconds": quantum_start, "quantum_end_seconds": quantum_end,
                "classical_start_seconds": classical_start, "classical_end_seconds": classical_end,
                "waiting_seconds": max(0.0, classical_start - ready),
                "quantum_modeled_seconds": quantum_seconds, "simulator_seconds": simulator_seconds,
                "classical_seconds": classical_seconds, "energy": result.energy,
                "energy_improvement_observed": None if previous_energy is None else previous_energy - result.energy,
                "unique": result.unique, "duplicates": result.duplicates,
                "new_unique": new_unique, "unique_valid": len(valid_counts), "invalid": int(len(samples) - len(valid_samples)),
                "marginal_unique_rate": (new_unique / action.additional_shots
                                         if action.additional_shots else 0.0),
                "max_valid_configurations": max_configs, "configuration_coverage": len(valid_counts) / max_configs,
                "singleton_count": singleton_count, "estimated_unseen_mass": singleton_count / len(samples) if len(samples) else 0.0,
                "sampling_entropy": entropy, "available_configurations": len(valid_counts),
                "utilized_configurations": result.determinant_dimension,
                "orbital_occupation_change": None, "eigensolver_residual": None,
                "cpu_seconds": measurement["cpu_seconds"], "peak_rss_bytes": measurement["peak_rss_bytes"],
                "end_seconds": classical_end,
                "candidate_utilities": decision.get("candidate_utilities", decision if isinstance(decision, dict) else {}),
                "candidate_predictions": decision.get("candidate_predictions", {}) if isinstance(decision, dict) else {},
                "selected_utility": decision.get("selected_utility") if isinstance(decision, dict) else None,
                "predicted_scientific_progress": selected_prediction.get("progress"),
                "predicted_resource_cost_seconds": selected_prediction.get("cost_seconds"),
                "actual_scientific_progress": actual_progress,
                "actual_resource_cost_seconds": quantum_seconds + action.processors * classical_seconds,
                "progress_prediction_error": None if selected_prediction.get("progress") is None else actual_progress - selected_prediction.get("progress"),
                "decision_reason": "pilot" if not job.history else "highest observed-progress-per-resource utility",
            }
            job.history.append(observation)
            job.ready_seconds = classical_end
            clock = max(clock, quantum_end, classical_end)
            timeline.append(observation)
            if len(job.history) >= job.max_rounds:
                job.termination_reason = "max_iterations"
            elif len(job.history) >= self.min_iterations and valid_counts and len(valid_counts) >= max_configs:
                job.termination_reason = "configuration_space_exhausted"
            elif len(job.history) >= self.min_iterations + 1:
                recent = job.history[-2:]
                if all(item["new_unique"] / max(item["additional_shots"], 1) <= self.marginal_unique_floor and
                       abs(item["energy_improvement_observed"] or 0.0) <= self.energy_tolerance for item in recent):
                    job.termination_reason = "progress_stagnation"
            if job.termination_reason is None:
                pending.append(job)
        return {"scheduler": self.name, "makespan_seconds": clock, "timeline": timeline,
                "jobs": [{"job_id": j.job_id, "requested_shots": j.requested_shots,
                           "modeled_quantum_seconds": j.modeled_quantum_seconds,
                           "processor_seconds": j.processor_seconds, "final_energy": j.history[-1]["energy"],
                           "rounds": len(j.history), "waiting_seconds": j.waiting_seconds,
                           "termination_reason": j.termination_reason, "history": j.history} for j in jobs]}


class FIFOScheduler(Scheduler):
    name = "fifo_fixed"

    def choose(self, job, available_processors):
        if not job.history:
            return Action("initial_fixed", 500, 100, min(2, available_processors))
        return Action("fixed_followup", 500, 100, min(2, available_processors))


