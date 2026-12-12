"""Small, auditable BAPS feasibility components.

This module deliberately reuses the validated DDS WorkerAdapter and explicit
subspace worker. It contains no molecular preparation or oracle decisions.
References are loaded only by the offline evaluation code.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from qiskit_addon_sqd.fermion import batch_to_ci_strings

from experiments.demand_driven_sampling.source_code.shared.subspace import Subspace


def signature(alpha, beta):
    payload = json.dumps([list(sorted(set(alpha))), list(sorted(set(beta)))],
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def good_turing(singletons, observations):
    return float(singletons / observations) if observations else 0.0


@dataclass
class Discovery:
    shots: int
    valid_samples: int
    unique_configurations: int
    unique_alpha: int
    unique_beta: int
    duplicate_fraction: float
    new_configurations: int
    new_alpha: int
    new_beta: int
    alpha_singletons: int
    beta_singletons: int
    alpha_unseen_mass: float
    beta_unseen_mass: float
    configuration_coverage: float


class BAPSPool:
    def __init__(self, n, ne, theoretical):
        self.n = int(n)
        self.ne = tuple(map(int, ne))
        self.theoretical = int(theoretical)
        self.valid_counts = Counter()
        self.alpha_counts = Counter()
        self.beta_counts = Counter()
        self.shots = 0
        self.valid_samples = 0
        self._last_config = 0
        self._last_alpha = 0
        self._last_beta = 0

    def ingest(self, samples):
        before = (len(self.valid_counts), len(self.alpha_counts), len(self.beta_counts))
        for sample in samples:
            bits = tuple(bool(x) for x in sample)
            self.shots += 1
            if sum(bits[:self.n]) != self.ne[1] or sum(bits[self.n:]) != self.ne[0]:
                continue
            self.valid_samples += 1
            self.valid_counts[bits] += 1
            # Integer encodings are sufficient for discovery frequencies and
            # avoid a Python/qiskit conversion per shot. The solver-facing
            # signature is still produced by batch_to_ci_strings below.
            alpha_key = sum(int(bit) << index for index, bit in enumerate(bits[:self.n]))
            beta_key = sum(int(bit) << index for index, bit in enumerate(bits[self.n:]))
            self.alpha_counts[alpha_key] += 1
            self.beta_counts[beta_key] += 1
        after = (len(self.valid_counts), len(self.alpha_counts), len(self.beta_counts))
        row = Discovery(
            self.shots, self.valid_samples, after[0], after[1], after[2],
            1.0 - sum(self.valid_counts.values()) / self.shots if self.shots else 0.0,
            after[0] - before[0], after[1] - before[1], after[2] - before[2],
            sum(v == 1 for v in self.alpha_counts.values()),
            sum(v == 1 for v in self.beta_counts.values()),
            good_turing(sum(v == 1 for v in self.alpha_counts.values()), self.valid_samples),
            good_turing(sum(v == 1 for v in self.beta_counts.values()), self.valid_samples),
            after[0] / self.theoretical if self.theoretical else 0.0,
        )
        self._last_config, self._last_alpha, self._last_beta = after
        return row

    def ranked(self):
        return sorted(self.valid_counts.items(), key=lambda pair: (-pair[1], pair[0]))

    def candidate(self, target_dimension, previous=None, memory_feasible=lambda _: True):
        ranked = self.ranked()
        if not ranked:
            return None
        previous_keys = list(previous.selected_configurations) if previous else []
        requested = max(len(previous_keys) + 1, 1)
        # The ladder is dimension-controlled: double selected configurations
        # until the actual determinant dimension reaches the target.
        while requested <= len(ranked):
            selected = previous_keys[:]
            seen = set(selected)
            for key, _count in ranked:
                if len(selected) >= requested:
                    break
                if key not in seen:
                    selected.append(key); seen.add(key)
            bits = np.asarray(selected, dtype=bool)
            alpha, beta = batch_to_ci_strings(bits, self.n)
            subspace = Subspace(
                tuple(selected), tuple(sorted(set(map(int, alpha)))),
                tuple(sorted(set(map(int, beta))))
            )
            if (subspace.dimension >= target_dimension and
                    (previous is None or subspace.contains(previous)) and
                    (previous is None or subspace.dimension > previous.dimension) and
                    memory_feasible(subspace)):
                return subspace
            requested = min(len(ranked), max(requested + 1, requested * 2))
            if requested == len(ranked) and subspace.dimension < target_dimension:
                break
        return None


@dataclass
class Fit:
    exponent: float
    asymptote: float
    coefficient: float
    prediction_error: float | None

    def predict(self, dimension):
        return self.asymptote + self.coefficient * float(dimension) ** (-self.exponent)


def fit_fixed_exponents(observations, exponents=(.5, 1.0, 1.5, 2.0)):
    """Fit E_inf + a D^-b with a constrained nonnegative coefficient."""
    if len(observations) < 4:
        return []
    observations = sorted((int(d), float(e)) for d, e in observations)
    fits = []
    for exponent in exponents:
        x = np.asarray([[1.0, d ** (-exponent)] for d, _ in observations])
        y = np.asarray([e for _, e in observations])
        params, *_ = np.linalg.lstsq(x, y, rcond=None)
        asymptote, coefficient = map(float, params)
        if not (math.isfinite(asymptote) and math.isfinite(coefficient)) or coefficient < 0:
            continue
        residual = float(np.sqrt(np.mean((x @ params - y) ** 2)))
        fits.append(Fit(float(exponent), asymptote, coefficient, residual))
    return fits


def median_target_dimension(fits, epsilon):
    targets = []
    for fit in fits:
        if fit.coefficient <= 0:
            continue
        targets.append((fit.coefficient / epsilon) ** (1.0 / fit.exponent))
    return float(np.median(targets)) if targets else None


def conservative_gap(current_energy, fits):
    if current_energy is None or not fits:
        return None
    return max(0.0, float(current_energy) - min(fit.asymptote for fit in fits))


class SignatureEnergyCache:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.rows = json.loads(self.path.read_text()) if self.path.exists() else {}

    def key(self, hamiltonian, subspace, settings):
        return hashlib.sha256(json.dumps({
            "hamiltonian": hamiltonian,
            "signature": subspace.signature_hash,
            "alpha": list(subspace.alpha_strings),
            "beta": list(subspace.beta_strings),
            "settings": settings,
        }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def get(self, key):
        return self.rows.get(key)

    def put(self, key, value):
        self.rows[key] = value
        self.path.write_text(json.dumps(self.rows, indent=2, allow_nan=False))

