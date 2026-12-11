from source_code.scheduler import Action, Scheduler

class PolluxInspiredScheduler(Scheduler):
    """Goodput-inspired adaptation: progress per measured/modelled cost."""
    name = "pollux_inspired"
    def choose(self, job, available_processors):
        if not job.history:
            return Action("goodput_pilot", 300, 100, min(2, available_processors))
        last = job.history[-1]
        max_configs = max(last["max_valid_configurations"], 1)
        energy_scale = max(abs(last["energy"]), 1.0)
        candidates = [
            Action("goodput_sample", 300, last["batch_size"], min(2, available_processors)),
            Action("goodput_batch", 0, min(400, last["batch_size"] * 2), min(2, available_processors)),
            Action("goodput_cpu", 300, last["batch_size"], min(4, available_processors)),
        ]
        scores = {}
        for action in candidates:
            expected = 0.5 * (last["marginal_unique_rate"] * action.additional_shots / max_configs) + 0.5 * abs(last["energy_improvement_observed"] or 0.0) / energy_scale
            cost = action.additional_shots * self.quantum_seconds_per_shot + action.processors * max(last["classical_seconds"], 1e-6)
            scores[action.name] = expected / max(cost, 1e-9)
        job._last_decision = {"candidate_utilities": scores, "selected_utility": max(scores.values())}
        return max(candidates, key=lambda action: scores[action.name])
