import math
import unittest

try:
    from ..dds import (CPUProfile, DDSController, SamplePool,
                       adaptive_sampling_chunk, growth_factor)
except ImportError:  # repository's legacy discovery command
    from source_code.dds import (CPUProfile, DDSController, SamplePool,
                                 adaptive_sampling_chunk, growth_factor)


class DDSTests(unittest.TestCase):
    def test_incremental_pool_preserves_frequencies_and_hides_future(self):
        pool = SamplePool([("a",), ("b",), ("a",), ("c",)])
        first = pool.reveal(2)
        self.assertEqual(first["actual_shots"], 2)
        self.assertEqual(pool.counts[("a",)], 1)
        self.assertNotIn(("c",), pool.counts)
        second = pool.reveal(2)
        self.assertEqual(second["actual_shots"], 2)
        self.assertEqual(pool.counts[("a",)], 2)
        self.assertEqual(pool.revealed, 4)

    def test_reproducible_prefix(self):
        stream = [(i % 3,) for i in range(20)]
        left = SamplePool(stream); right = SamplePool(stream)
        self.assertEqual(left.reveal(7), right.reveal(7))
        self.assertEqual(left.counts, right.counts)

    def test_adaptive_chunk_and_zero_when_target_met(self):
        self.assertEqual(adaptive_sampling_chunk(10, .01, 10000), 1000)
        self.assertEqual(adaptive_sampling_chunk(10, 1.0, 200), 200)
        controller = DDSController(100, alpha=1.0)
        pool = SamplePool([(i,) for i in range(100)])
        pool.reveal(100)
        self.assertEqual(controller.sample_request(pool), 0)

    def test_growth_boundaries(self):
        self.assertEqual(growth_factor(None, initial=True), 1.5)
        self.assertEqual(growth_factor(5.0), 2.0)
        self.assertEqual(growth_factor(1.0), 1.5)
        self.assertEqual(growth_factor(.1), 1.25)
        self.assertEqual(growth_factor(.0999), 1.25)

    def test_best_energy_does_not_reward_deterioration(self):
        pool = SamplePool([(i,) for i in range(10)])
        pool.reveal(10)
        controller = DDSController(10)
        controller.observe_solve(energy=-1.0, converged=True, determinant_dimension=2,
                                 selected_count=2, solver_seconds=1, processors=1,
                                 peak_memory_bytes=1, pool=pool)
        row = controller.observe_solve(energy=-.9, converged=True, determinant_dimension=2,
                                       selected_count=2, solver_seconds=1, processors=1,
                                       peak_memory_bytes=1, pool=pool)
        self.assertEqual(row["improvement_mha"], 0.0)
        self.assertEqual(controller.state.best_energy, -1.0)

    def test_profile_selection_and_memory_limit(self):
        profile = CPUProfile({100: {1: 10., 2: 6., 4: 4., 8: 4., 16: 5.}})
        self.assertEqual(profile.choose(100, 16)[0], 4)
        pool = SamplePool([(i,) for i in range(10)]); pool.reveal(10)
        controller = DDSController(10, memory_limit_bytes=100)
        controller.observe_solve(energy=-1, converged=True, determinant_dimension=2,
                                 selected_count=2, solver_seconds=1, processors=1,
                                 peak_memory_bytes=101, pool=pool)
        self.assertEqual(controller.finish_reason(pool), "memory_limit")

    def test_saturation_and_termination_reasons(self):
        pool = SamplePool([("same",)] * 10000)
        controller = DDSController(100, max_shots=10000)
        pool.reveal(1)
        for _ in range(3):
            obs = pool.reveal(1000)
            controller.record_sampling(obs)
        self.assertEqual(controller.state.sampling_saturation_count, 3)
        self.assertIsNone(controller.finish_reason(pool))  # no scientific stagnation claim yet
        controller.state.stagnation_count = 3
        self.assertEqual(controller.finish_reason(pool), "estimated_convergence")

    def test_no_reference_field(self):
        self.assertFalse(any("reference" in field.lower() for field in vars(DDSController(10))))


if __name__ == "__main__":
    unittest.main()
