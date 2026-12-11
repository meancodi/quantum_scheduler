from dataclasses import dataclass
import time
from qiskit_addon_sqd.fermion import diagonalize_fermionic_hamiltonian
from .sample_pool import SamplePool

@dataclass
class SQDResult:
    shots: int; unique: int; duplicates: int; batch_size: int; determinant_dimension: int
    energy: float; seconds: float; converged: bool

class SQDExecution:
    def __init__(self, data): self.data = data; self.pool = SamplePool()
    def add_samples(self, samples): self.pool.add(samples)
    def run(self, batch_size, seed=7):
        start = time.perf_counter()
        # qiskit-addon-sqd accumulates bit columns into integer CI strings.
        # uint8 overflows for orbitals whose bit weights exceed 255 (e.g. N2),
        # so pass a wider integer view while keeping the compact pool storage.
        result = diagonalize_fermionic_hamiltonian(self.data.h1, self.data.h2, self.pool.samples.astype("int64", copy=False),
            samples_per_batch=min(batch_size, len(self.pool.samples)), norb=self.data.n_orbitals,
            nelec=(self.data.n_alpha, self.data.n_beta), max_iterations=1, seed=seed)
        seconds = time.perf_counter() - start
        unique = self.pool.unique()
        return SQDResult(len(self.pool.samples), unique, self.pool.duplicates(), batch_size,
                         unique, float(result.energy) + self.data.nuclear_repulsion, seconds, True)
