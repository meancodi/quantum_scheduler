from collections import Counter
import numpy as np

class SamplePool:
    def __init__(self): self.samples = np.empty((0, 0), dtype=np.uint8)
    def add(self, samples):
        samples = np.asarray(samples, dtype=np.uint8)
        self.samples = samples.copy() if not self.samples.size else np.vstack((self.samples, samples))
    def counts(self): return Counter(map(tuple, self.samples.tolist()))
    def unique(self): return len(self.counts())
    def duplicates(self): return len(self.samples) - self.unique()
