import math


def next_batch_size(current_batch, last_gain_mha, feasible_batch_limit, config):
    if current_batch >= feasible_batch_limit:
        return current_batch
    if not config.adaptive_batch or last_gain_mha is None:
        factor = 1.5
    elif last_gain_mha >= config.high_progress_mha:
        factor = 2.0
    elif last_gain_mha >= config.moderate_progress_mha:
        factor = 1.5
    else:
        factor = 1.25
    return min(max(current_batch + 1, math.ceil(current_batch * factor)), feasible_batch_limit)


def target_unique(requested_batch, theoretical_configurations, alpha):
    return min(math.ceil(alpha * requested_batch), theoretical_configurations)


def next_sampling_chunk(shortage, discovery_rate, remaining_shots, config):
    if shortage <= 0 or remaining_shots <= 0:
        return 0
    if not config.adaptive_sampling or discovery_rate is None:
        return min(config.initial_shots, remaining_shots)
    estimate = math.ceil(shortage / max(discovery_rate, 1e-6))
    return min(max(config.min_chunk, min(estimate, config.max_chunk)), remaining_shots)
