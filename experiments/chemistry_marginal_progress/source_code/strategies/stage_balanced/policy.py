from source_code.scheduler import Action, Scheduler

class StageBalancedScheduler(Scheduler):
    """Balances modeled quantum-stage time and measured classical-stage time."""
    name = "stage_balanced"
    def choose(self, job, available_processors):
        if not job.history:
            return Action("balanced_pilot", 400, 100, min(2, available_processors))
        last = job.history[-1]
        if last["quantum_modeled_seconds"] > last["classical_seconds"] * 10:
            return Action("balanced_expand_classical", 0, min(300, last["batch_size"] * 2), min(2, available_processors))
        return Action("balanced_sample", 400, last["batch_size"], min(2, available_processors))
