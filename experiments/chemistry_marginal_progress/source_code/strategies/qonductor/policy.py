from source_code.scheduler import Action, Scheduler

class QonductorScheduler(Scheduler):
    """Queue-oriented local adaptation with bounded quantum/classical stage slices.

    Cloud/QPU orchestration mechanisms are unavailable on this laptop, so this
    is explicitly an adaptation, not a reproduction of the full Qonductor system.
    """
    name = "qonductor_adaptation"
    def choose(self, job, available_processors):
        return Action("qonductor_quantum_slice" if not job.history else "qonductor_classical_slice", 350, 100, min(2, available_processors))
