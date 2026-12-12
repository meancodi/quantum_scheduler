def calculate_resources(state, total_shots, time_per_shot, submission_overhead,
                        selection_seconds, controller_seconds,
                        sample_ingestion_seconds=0.0,
                        other_execution_seconds=0.0):
    quantum = total_shots * time_per_shot + state.quantum_submissions * submission_overhead
    total_other_execution = sample_ingestion_seconds + other_execution_seconds
    completion = (quantum + state.total_worker_wall_seconds + selection_seconds
                  + controller_seconds + total_other_execution)
    return {
        "requested_shots": total_shots, "quantum_submissions": state.quantum_submissions,
        "modeled_quantum_seconds": quantum,
        "measured_solver_seconds": state.total_solver_seconds,
        "total_worker_wall_seconds": state.total_worker_wall_seconds,
        "selection_seconds": selection_seconds,
        "controller_seconds": controller_seconds,
        "sample_ingestion_seconds": sample_ingestion_seconds,
        # Sample ingestion is retained as its own field while also being part
        # of the non-worker execution-overhead term used by the completion
        # model. The unclassified remainder is kept separately.
        "other_execution_seconds": total_other_execution,
        "unclassified_other_execution_seconds": other_execution_seconds,
        "solver_processor_seconds": state.total_solver_processor_seconds,
        "worker_processor_seconds": state.total_worker_processor_seconds,
        "solver_processor_hours": state.total_solver_processor_seconds / 3600,
        "worker_processor_hours": state.total_worker_processor_seconds / 3600,
        "allocated_processor_seconds": state.total_worker_processor_seconds,
        "allocated_processor_hours": state.total_worker_processor_seconds / 3600,
        "peak_memory_bytes": state.peak_memory_bytes, "modeled_completion_seconds": completion,
        "classical_solves": state.solve_count, "best_energy": state.best_energy,
        "termination_reason": state.termination_reason,
    }
