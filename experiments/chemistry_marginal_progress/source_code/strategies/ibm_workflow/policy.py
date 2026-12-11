from source_code.scheduler import Action, Scheduler

class IBMWorkflowScheduler(Scheduler):
    """Local workflow-stage adaptation of IBM's SQD scheduling example."""
    name = "ibm_sqd_workflow_adaptation"
    def choose(self, job, available_processors):
        if not job.history:
            return Action("workflow_quantum_stage", 500, 100, min(2, available_processors))
        return Action("workflow_classical_stage", 250, 200, min(2, available_processors))
