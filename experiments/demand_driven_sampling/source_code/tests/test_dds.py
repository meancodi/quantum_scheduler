import math
import unittest
from dataclasses import replace

try:
    from ..shared.config import DDSConfig
    from ..shared.decisions import next_batch_size, next_sampling_chunk
    from ..shared.resources import calculate_resources
    from ..shared.runner import DDSRunner
    from ..shared.sampling import DiscoveryHistory, SamplePool, SampleProvider
    from ..shared.state import RunState, SolveResult, observe_solve
    from ..shared.subspace import Subspace
except ImportError:
    from experiments.demand_driven_sampling.source_code.shared.config import DDSConfig
    from experiments.demand_driven_sampling.source_code.shared.decisions import next_batch_size, next_sampling_chunk
    from experiments.demand_driven_sampling.source_code.shared.resources import calculate_resources
    from experiments.demand_driven_sampling.source_code.shared.runner import DDSRunner
    from experiments.demand_driven_sampling.source_code.shared.sampling import DiscoveryHistory, SamplePool, SampleProvider
    from experiments.demand_driven_sampling.source_code.shared.state import RunState, SolveResult, observe_solve
    from experiments.demand_driven_sampling.source_code.shared.subspace import Subspace


class FakeWorker:
    def __init__(self):
        self.calls = []

    def build_subspace(self, pool, requested_batch, previous_subspace=None):
        selected = tuple(sorted(pool.valid_counts)[:requested_batch])
        return Subspace(selected, selected, (0,)) if selected else None

    def memory_feasible(self, subspace):
        return True

    def solve(self, subspace, processors, pool):
        self.calls.append((subspace.signature, processors, pool.total_shots))
        return SolveResult(-1.0 - .001 * subspace.dimension, True, .01, processors, 1)


class DDSRegressionTests(unittest.TestCase):
    def test_fixed_batch_growth(self):
        self.assertEqual(next_batch_size(100, 0.0, 1000, DDSConfig(adaptive_batch=False)), 150)

    def test_growth_boundaries(self):
        c = DDSConfig()
        self.assertEqual(next_batch_size(100, 5.0, 1000, c), 200)
        self.assertEqual(next_batch_size(100, 1.0, 1000, c), 150)
        self.assertEqual(next_batch_size(100, .1, 1000, c), 125)
        self.assertEqual(next_batch_size(100, 0.0, 1000, c), 125)

    def test_sampling_chunk_bounds(self):
        c = DDSConfig()
        self.assertEqual(next_sampling_chunk(100, .1, 100000, c), 1000)
        self.assertEqual(next_sampling_chunk(1, 1.0, 100000, c), 500)
        self.assertEqual(next_sampling_chunk(1000, 0.0, 100000, c), 10000)
        self.assertEqual(next_sampling_chunk(1000, 0.0, 200, c), 200)
        self.assertEqual(next_sampling_chunk(0, .1, 100000, c), 0)

    def test_valid_discovery_and_frequency(self):
        pool = SamplePool(lambda x: sum(x) == 2)
        obs = pool.ingest([(1, 1, 0), (1, 0, 0), (1, 0, 1), (1, 1, 0)], 4)
        self.assertEqual(obs.new_valid_unique, 2)
        self.assertEqual(obs.total_valid_unique, 2)
        self.assertEqual(obs.discovery_rate, .5)
        self.assertEqual(pool.valid_counts[(1, 1, 0)], 2)

    def test_subspace_dimension_and_non_nested(self):
        old = Subspace((), (1, 2), (3, 4))
        new = Subspace((), (1, 5, 6), (3, 4))
        self.assertEqual(Subspace((), (1, 2, 3), (4, 5, 6, 7)).dimension, 12)
        self.assertFalse(new.contains(old))

    def test_nonconverged_does_not_update_best_or_reset_stagnation(self):
        pool = SamplePool(lambda x: True); pool.ingest([(0,)], 1)
        discovery = DiscoveryHistory(DDSConfig()); state = RunState()
        sub = Subspace(((0,),), (0,), (0,))
        observe_solve(state, SolveResult(-2., True, 1., 1, 1), sub, pool, discovery, DDSConfig(), "initial")
        state.stagnation_count = 2
        row = observe_solve(state, SolveResult(-3., False, 1., 1, 1), sub, pool, discovery, DDSConfig(), "failed")
        self.assertEqual(state.best_energy, -2.)
        self.assertEqual(row["gain_mha"], None)
        self.assertEqual(state.termination_reason, "solver_failure")

    def test_saturation_is_not_convergence_and_pool_can_expand(self):
        c = DDSConfig(max_iterations=3)
        provider = SampleProvider([(i,) for i in range(1000)])
        runner = DDSRunner(provider, FakeWorker(), 1000, c, is_valid=lambda x: True)
        runner.sample(1, "seed")
        runner.sample(500, "chunk")
        self.assertFalse(runner.discovery.saturated)

    def test_runner_uses_real_callbacks_and_no_duplicate_signature(self):
        worker = FakeWorker()
        stream = SampleProvider([(i,) for i in range(100)])
        runner = DDSRunner(stream, worker, 100, replace(DDSConfig(), max_iterations=2), is_valid=lambda x: True)
        state = runner.run()
        self.assertGreaterEqual(len(worker.calls), 1)
        self.assertEqual(len({call[0] for call in worker.calls}), len(worker.calls))
        self.assertIn(state.termination_reason, {"iteration_budget_exhausted", "configuration_space_exhausted", "no_feasible_expansion", "shot_budget_exhausted"})

    def test_future_samples_are_not_in_pool(self):
        provider = SampleProvider([(0,), (1,), (2,)])
        visible = provider.request(1)
        pool = SamplePool(lambda x: True); pool.ingest(visible, 1)
        self.assertEqual(pool.unique_valid, 1)
        self.assertEqual(provider.remaining, 2)

    def test_resources_charge_submissions_and_failed_solves(self):
        state = RunState(quantum_submissions=2, total_solver_seconds=3., total_processor_seconds=6., solve_count=2, peak_memory_bytes=10)
        result = calculate_resources(state, 1000, 10e-6, .02, 1., .5)
        self.assertAlmostEqual(result["modeled_quantum_seconds"], .05)
        self.assertEqual(result["classical_solves"], 2)

    def test_variants_only_change_flags(self):
        base = DDSConfig()
        variants = [replace(base, adaptive_sampling=False, adaptive_batch=False, adaptive_cpu=False),
                    replace(base, adaptive_sampling=True, adaptive_batch=False, adaptive_cpu=False),
                    replace(base, adaptive_sampling=True, adaptive_batch=True, adaptive_cpu=False), base]
        self.assertEqual([(v.adaptive_sampling, v.adaptive_batch, v.adaptive_cpu) for v in variants],
                         [(False, False, False), (True, False, False), (True, True, False), (True, True, True)])


if __name__ == "__main__":
    unittest.main()
