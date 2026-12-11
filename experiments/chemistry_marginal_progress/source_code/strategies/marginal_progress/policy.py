import math
from source_code.scheduler import Action, Scheduler

class MarginalProgressScheduler(Scheduler):
    """Proposed chemistry-informed progress-per-resource policy."""
    name = "chemistry_marginal_progress"

    def choose(self, job, available_processors):
        if not job.history:
            pilot = 250 if job.data.n_orbitals <= 2 else 500
            return Action("chemistry_informed_pilot", pilot, 100, min(2, available_processors))
        last = job.history[-1]
        unique_rate = last["marginal_unique_rate"]
        energy_gain = abs(last["energy_improvement_observed"] or 0.0)
        max_configs = max(last["max_valid_configurations"], 1)
        energy_scale = max(abs(last["energy"]), 1.0)
        candidates = [
            Action("sample_more", 250, last["batch_size"], min(2, available_processors)),
            Action("expand_batch", 0, min(500, last["batch_size"] * 2), min(2, available_processors)),
            Action("sample_with_more_cpu", 250, last["batch_size"], min(4, available_processors)),
        ]
        utilities = {}; predictions = {}; best = candidates[0]; best_utility = float("-inf")
        classical_cost = max(last["classical_seconds"], 1e-6)
        for action in candidates:
            expected_new = unique_rate * action.additional_shots
            # Both terms are dimensionless normalized progress fractions.
            discovery_progress = expected_new / max_configs
            energy_progress = (energy_gain / energy_scale) * (1.0 if action.additional_shots else 0.5)
            expected_progress = 0.5 * discovery_progress + 0.5 * energy_progress
            expected_cost = action.additional_shots * self.quantum_seconds_per_shot + action.processors * classical_cost
            utility = expected_progress / max(expected_cost, 1e-9)
            utilities[action.name] = utility
            predictions[action.name] = {"progress": expected_progress, "cost_seconds": expected_cost}
            if utility > best_utility: best, best_utility = action, utility
        job._last_decision = {"candidate_utilities": utilities, "candidate_predictions": predictions,
                              "selected_utility": best_utility,
                              "selected_prediction": predictions[best.name]}
        return best
