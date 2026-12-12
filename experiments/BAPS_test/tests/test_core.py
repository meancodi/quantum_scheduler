import json
import tempfile
import unittest
from pathlib import Path

from experiments.BAPS_test.source_code.core import (
    BAPSPool, SignatureEnergyCache, conservative_gap, fit_fixed_exponents,
    good_turing, median_target_dimension, signature,
)


class CoreTests(unittest.TestCase):
    def test_signature_is_deterministic_and_nested(self):
        a = signature((1, 2), (3,))
        self.assertEqual(a, signature((1, 2), (3,)))
        from experiments.demand_driven_sampling.source_code.shared.subspace import Subspace
        small = Subspace((1,), (1,), (2,))
        large = Subspace((1, 2), (1, 3), (2, 4))
        self.assertTrue(large.contains(small))

    def test_good_turing_and_fit(self):
        self.assertAlmostEqual(good_turing(1, 10), .1)
        self.assertEqual(fit_fixed_exponents([(1, 0.0), (2, -.1), (3, -.12) ]), [])
        fits = fit_fixed_exponents([(1, 1.0), (2, .5), (4, .25), (8, .125)])
        self.assertTrue(fits)
        self.assertGreater(median_target_dimension(fits, .01), 1)
        self.assertIsNone(conservative_gap(-.1, []))

    def test_pool_does_not_see_future_samples(self):
        import numpy as np
        pool = BAPSPool(2, (1, 1), 4)
        samples = np.asarray([[1, 0, 1, 0], [0, 1, 0, 1]], dtype=np.uint8)
        pool.ingest(samples[:1])
        self.assertEqual(len(pool.valid_counts), 1)
        pool.ingest(samples[1:])
        self.assertEqual(len(pool.valid_counts), 2)
        self.assertIsNotNone(pool.candidate(1))

    def test_cache_identity_includes_exact_signature(self):
        from experiments.demand_driven_sampling.source_code.shared.subspace import Subspace
        with tempfile.TemporaryDirectory() as d:
            c = SignatureEnergyCache(Path(d) / "cache.json")
            a = Subspace((1,), (1,), (2,))
            b = Subspace((1, 2), (1, 3), (2, 4))
            self.assertNotEqual(c.key("h", a, {"tol": 1e-9}), c.key("h", b, {"tol": 1e-9}))


if __name__ == "__main__":
    unittest.main()
