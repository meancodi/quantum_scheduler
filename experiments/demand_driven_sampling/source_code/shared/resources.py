def calculate_resources(state, total_shots, time_per_shot, submission_overhead,
                        selection_seconds, controller_seconds, other_execution_seconds=0.0):
    quantum = total_shots * time_per_shot + state.quantum_submissions * submission_overhead
    completion = quantum + state.total_solver_seconds + selection_seconds + controller_seconds + other_execution_seconds
    return {
        "requested_shots": total_shots, "quantum_submissions": state.quantum_submissions,
        "modeled_quantum_seconds": quantum, "measured_solver_seconds": state.total_solver_seconds,
        "allocated_processor_seconds": state.total_processor_seconds,
        "allocated_processor_hours": state.total_processor_seconds / 3600,
        "peak_memory_bytes": state.peak_memory_bytes, "modeled_completion_seconds": completion,
        "classical_solves": state.solve_count, "best_energy": state.best_energy,
        "termination_reason": state.termination_reason,
    }
