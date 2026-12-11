from source_code.scheduler import Action, Scheduler

class FIFOScheduler(Scheduler):
    """Fixed tuned allocation, preserving FIFO arrival order."""
    name = "tuned_fixed_fifo"
    def choose(self, job, available_processors):
        return Action("fixed_initial" if not job.history else "fixed_followup", 500, 100, min(2, available_processors))
