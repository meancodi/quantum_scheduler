import unittest
import numpy as np

from source_code.shared.molecules import workloads
from source_code.shared.quantum_sampler import prepare_circuit, sample
from source_code.shared.sample_pool import SamplePool

class SharedTests(unittest.TestCase):
    def test_sampling_is_reproducible(self):
        circuit = prepare_circuit(4, 7)
        a, _ = sample(circuit, 100, 7); b, _ = sample(circuit, 100, 7)
        np.testing.assert_array_equal(a, b)

    def test_pool_accumulates_and_counts_duplicates(self):
        pool = SamplePool(); pool.add(np.array([[0, 1], [0, 1], [1, 0]], dtype=np.uint8))
        self.assertEqual(pool.unique(), 2); self.assertEqual(pool.duplicates(), 1)

    def test_workloads_are_stable(self):
        self.assertEqual(workloads(), workloads())

if __name__ == "__main__": unittest.main()
