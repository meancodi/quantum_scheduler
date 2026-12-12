import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SolveResult:
    energy: float
    converged: bool
    solver_seconds: float | None
    processors: int
    peak_memory_bytes: int
    orbital_occupations: object = None
    worker_wall_seconds: float | None = None
    status: str = "completed"
    error: str | None = None


@dataclass
class RunState:
    best_energy: float | None = None
    current_energy: float | None = None
    requested_batch: int = 100
    stagnation_count: int = 0
    solve_count: int = 0
    quantum_submissions: int = 0
    total_solver_seconds: float = 0.0
    total_worker_wall_seconds: float = 0.0
    total_solver_processor_seconds: float = 0.0
    total_worker_processor_seconds: float = 0.0
    # Compatibility alias retained for existing reports; it is the primary
    # allocated worker cost, not the solver-only cost.
    total_processor_seconds: float = 0.0
    peak_memory_bytes: int = 0
    last_gain_mha: float | None = None
    previous_subspace: object = None
    previous_shot_count: int = 0
    history: list = field(default_factory=list)
    solved_signatures: set = field(default_factory=set)
    termination_reason: str | None = None


def observe_solve(state, result, subspace, pool, discovery, config, decision_reason):
    state.solve_count += 1
    solver_seconds = result.solver_seconds
    worker_wall_seconds = result.worker_wall_seconds
    if worker_wall_seconds is None:
        worker_wall_seconds = solver_seconds if solver_seconds is not None else 0.0
    solver_processor_seconds = (
        result.processors * solver_seconds if solver_seconds is not None else None
    )
    worker_processor_seconds = result.processors * worker_wall_seconds
    if solver_seconds is not None:
        state.total_solver_seconds += solver_seconds
    if solver_processor_seconds is not None:
        state.total_solver_processor_seconds += solver_processor_seconds
    state.total_worker_wall_seconds += worker_wall_seconds
    state.total_worker_processor_seconds += worker_processor_seconds
    state.total_processor_seconds = state.total_worker_processor_seconds
    state.peak_memory_bytes = max(state.peak_memory_bytes, result.peak_memory_bytes)
    valid = result.converged and math.isfinite(result.energy)
    previous_best = state.best_energy
    gain_ha = None
    if valid:
        state.current_energy = result.energy
        state.best_energy = result.energy if previous_best is None else min(previous_best, result.energy)
        if previous_best is not None:
            gain_ha = previous_best - state.best_energy
    gain_mha = gain_ha * 1000 if gain_ha is not None else None
    if valid and gain_mha is not None:
        state.last_gain_mha = gain_mha
        state.stagnation_count = state.stagnation_count + 1 if gain_mha < config.negligible_progress_mha else 0
    expansion_efficiency = None
    previous = state.previous_subspace
    if valid and gain_ha is not None and previous is not None and pool.total_shots == state.previous_shot_count and subspace.contains(previous) and subspace.dimension > previous.dimension:
        expansion_efficiency = gain_ha / (subspace.dimension - previous.dimension)
    entry = {
        "iteration": state.solve_count, "cumulative_shots": pool.total_shots,
        "unique_valid": pool.unique_valid, "requested_batch": state.requested_batch,
        "selected_count": subspace.selected_count,
        "actual_selected_batch": subspace.selected_count,
        "determinant_dimension": subspace.dimension,
        "subspace_signature": subspace.signature_hash,
        "configuration_surplus": pool.unique_valid - subspace.selected_count,
        "pool_utilization": subspace.selected_count / pool.unique_valid if pool.unique_valid else None,
        "discovery_rate": discovery.weighted_rate,
        "energy": result.energy if valid else None,
        "current_energy": state.current_energy,
        "best_energy": state.best_energy, "gain_mha": gain_mha, "converged": valid,
        "processors": result.processors, "solver_seconds": solver_seconds,
        "worker_wall_seconds": worker_wall_seconds,
        "solver_processor_seconds": solver_processor_seconds,
        "worker_processor_seconds": worker_processor_seconds,
        "processor_seconds": worker_processor_seconds,
        "cumulative_solver_seconds": state.total_solver_seconds,
        "cumulative_worker_wall_seconds": state.total_worker_wall_seconds,
        "cumulative_solver_processor_seconds": state.total_solver_processor_seconds,
        "cumulative_worker_processor_seconds": state.total_worker_processor_seconds,
        "cumulative_resource_snapshot": {
            "solver_seconds": state.total_solver_seconds,
            "worker_wall_seconds": state.total_worker_wall_seconds,
            "solver_processor_seconds": state.total_solver_processor_seconds,
            "worker_processor_seconds": state.total_worker_processor_seconds,
            "peak_memory_bytes": state.peak_memory_bytes,
            "quantum_submissions": state.quantum_submissions,
        },
        "peak_memory_bytes": result.peak_memory_bytes, "expansion_efficiency": expansion_efficiency,
        "resource_efficiency": gain_ha / worker_processor_seconds if gain_ha is not None and worker_processor_seconds > 0 else None,
        "decision_reason": decision_reason,
        "status": result.status,
        "error": result.error,
    }
    state.history.append(entry)
    state.solved_signatures.add(subspace.signature)
    if valid:
        state.previous_subspace, state.previous_shot_count = subspace, pool.total_shots
    if not valid:
        state.termination_reason = "solver_failure"
    if result.status == "memory_limit" or result.peak_memory_bytes > config.memory_limit_bytes:
        state.termination_reason = "memory_limit"
    return entry
