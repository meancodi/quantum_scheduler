from source_code.scheduler import Action, Scheduler

class CPUAdaptiveScheduler(Scheduler):
    """Keeps sample increments fixed and adapts CPU allocation from measured time."""
    name = "cpu_adaptive"
    def choose(self, job, available_processors):
        if not job.history:
            return Action("cpu_fixed_samples", 500, 100, 1)
        last = job.history[-1]
        processors = 1 if last["classical_seconds"] < 0.01 else min(4, available_processors)
        return Action("cpu_reallocated", 500, 100, processors)
