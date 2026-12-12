from collections import Counter, deque
from dataclasses import dataclass


class SampleProvider:
    """Owns the complete stream; never pass this object to a controller."""
    def __init__(self, stream):
        self._stream = stream
        self._position = 0

    @property
    def remaining(self):
        return len(self._stream) - self._position

    def request(self, n):
        n = int(n)
        if n < 0:
            raise ValueError("Negative shot request")
        if n > self.remaining:
            raise RuntimeError("Sample stream exhausted")
        start, end = self._position, self._position + n
        self._position = end
        return self._stream[start:end]


@dataclass(frozen=True)
class SamplingObservation:
    requested_shots: int
    new_valid_unique: int
    total_valid_unique: int
    total_shots: int
    valid_samples: int
    discovery_rate: float
    duplicate_ratio: float


class SamplePool:
    def __init__(self, is_valid):
        self.counts = Counter()
        self.valid_counts = Counter()
        self.total_shots = 0
        self.valid_samples = 0
        self.is_valid = is_valid

    @staticmethod
    def normalize(sample):
        if hasattr(sample, "tolist"):
            sample = sample.tolist()
        if isinstance(sample, list):
            return tuple(sample)
        return sample

    @property
    def unique_valid(self):
        return len(self.valid_counts)

    def ingest(self, samples, requested_shots):
        if len(samples) != requested_shots:
            raise RuntimeError("Requested and returned shots differ")
        before = self.unique_valid
        for sample in samples:
            key = self.normalize(sample)
            self.counts[key] += 1
            if self.is_valid(key):
                self.valid_counts[key] += 1
                self.valid_samples += 1
        self.total_shots += requested_shots
        new_unique = self.unique_valid - before
        return SamplingObservation(
            requested_shots, new_unique, self.unique_valid, self.total_shots,
            self.valid_samples,
            new_unique / requested_shots if requested_shots else 0.0,
            1.0 - len(self.counts) / self.total_shots if self.total_shots else 0.0,
        )


class DiscoveryHistory:
    def __init__(self, config):
        self.config = config
        self.recent = deque(maxlen=config.saturation_window)
        self.low_discovery_streak = 0

    def update(self, observation):
        n, u = observation.requested_shots, observation.new_valid_unique
        if n <= 0:
            return
        self.recent.append((u, n))
        self.low_discovery_streak = self.low_discovery_streak + 1 if u / n < self.config.low_discovery_rate else 0

    @property
    def weighted_rate(self):
        shots = sum(n for _, n in self.recent)
        return sum(u for u, _ in self.recent) / shots if shots else None

    @property
    def saturated(self):
        return self.low_discovery_streak >= self.config.saturation_window
