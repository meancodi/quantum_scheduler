def choose_processors(dimension, profile, available_processors, config,
                      active_orbitals=None, hamiltonian_fingerprint=None,
                      subspace_signature=None):
    if not config.adaptive_cpu:
        return 1
    scored = []
    for p in config.cpu_choices:
        if p > available_processors:
            continue
        try:
            predicted = profile.predict(
                dimension, p,
                active_orbitals=active_orbitals,
                hamiltonian_fingerprint=hamiltonian_fingerprint,
                subspace_signature=subspace_signature,
            )
        except TypeError:
            predicted = profile.predict(dimension, p)
        if predicted is not None and predicted > 0:
            scored.append((predicted * (1 + config.cpu_penalty * p), p))
    return min(scored)[1] if scored else 1
