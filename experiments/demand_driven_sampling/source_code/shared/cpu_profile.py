def choose_processors(dimension, profile, available_processors, config):
    if not config.adaptive_cpu:
        return 1
    scored = []
    for p in config.cpu_choices:
        if p > available_processors:
            continue
        predicted = profile.predict(dimension, p)
        if predicted is not None and predicted > 0:
            scored.append((predicted * (1 + config.cpu_penalty * p), p))
    return min(scored)[1] if scored else 1
