from dataclasses import dataclass
import hashlib
import json


@dataclass(frozen=True)
class Subspace:
    selected_configurations: tuple
    alpha_strings: tuple
    beta_strings: tuple

    @property
    def selected_count(self):
        return len(self.selected_configurations)

    @property
    def dimension(self):
        return len(self.alpha_strings) * len(self.beta_strings)

    @property
    def signature(self):
        return self.alpha_strings, self.beta_strings

    @property
    def signature_hash(self):
        payload = json.dumps(
            [list(self.alpha_strings), list(self.beta_strings)],
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def contains(self, other):
        return set(other.alpha_strings).issubset(self.alpha_strings) and set(other.beta_strings).issubset(self.beta_strings)


def find_feasible_subspace(requested_batch, pool, previous_subspace, build_subspace, memory_feasible):
    k = min(requested_batch, pool.unique_valid)
    minimum = previous_subspace.selected_count if previous_subspace is not None else 1
    if k < minimum:
        return None
    while k >= minimum:
        candidate = build_subspace(pool=pool, requested_batch=k, previous_subspace=previous_subspace)
        if candidate is not None and memory_feasible(candidate):
            return candidate
        next_k = k // 2
        if next_k < minimum:
            break
        k = next_k
    return None
