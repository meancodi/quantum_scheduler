import json
import tempfile
import unittest
from pathlib import Path

try:
    from ..shared.state import RunState, SolveResult, observe_solve
    from ..shared.config import DDSConfig
    from ..shared.sampling import DiscoveryHistory, SamplePool
    from ..shared.subspace import Subspace
    from ..shared.worker_adapter import WorkerAdapter
    from ..shared.worker_adapter import CPUProfileTable
    from ..shared.resources import calculate_resources
    from ..shared.runner import DDSRunner
    from ..shared.sampling import SampleProvider
except ImportError:
    from experiments.demand_driven_sampling.source_code.shared.state import RunState, SolveResult, observe_solve
    from experiments.demand_driven_sampling.source_code.shared.config import DDSConfig
    from experiments.demand_driven_sampling.source_code.shared.sampling import DiscoveryHistory, SamplePool
    from experiments.demand_driven_sampling.source_code.shared.subspace import Subspace
    from experiments.demand_driven_sampling.source_code.shared.worker_adapter import WorkerAdapter
    from experiments.demand_driven_sampling.source_code.shared.worker_adapter import CPUProfileTable
    from experiments.demand_driven_sampling.source_code.shared.resources import calculate_resources
    from experiments.demand_driven_sampling.source_code.shared.runner import DDSRunner
    from experiments.demand_driven_sampling.source_code.shared.sampling import SampleProvider


class ResourceSafetyTests(unittest.TestCase):
    def test_cpu_profile_uses_three_matched_neighbors_for_each_processor(self):
        profiles = []
        for workload, dimension, orbitals in (("a", 100, 6), ("b", 400, 8), ("c", 1600, 10), ("d", 6400, 12)):
            for processors in (1, 2, 4):
                profiles.append({
                    "workload": workload, "subspace_signature": workload,
                    "determinant_dimension": dimension, "active_orbitals": orbitals,
                    "processors": processors, "median_solver_seconds": dimension / processors,
                })
        table = CPUProfileTable(profiles=profiles, neighbor_count=3)
        self.assertAlmostEqual(table.predict(500, 1, active_orbitals=8), 523.4724441464049)
        self.assertAlmostEqual(table.predict(500, 4, active_orbitals=8), 130.86811103660122)

    def test_failed_worker_charges_allocated_wall_time(self):
        pool = SamplePool(lambda sample: True)
        pool.ingest([(0,)], 1)
        state = RunState()
        result = SolveResult(float("nan"), False, None, 4, 123,
                             worker_wall_seconds=2.0, status="failed")
        observe_solve(state, result, Subspace(((0,),), (0,), (0,)), pool,
                      DiscoveryHistory(DDSConfig()), DDSConfig(), "failed")
        self.assertIsNone(state.history[0]["solver_seconds"])
        self.assertEqual(state.history[0]["worker_processor_seconds"], 8.0)
        self.assertEqual(state.total_worker_processor_seconds, 8.0)

    def test_cache_identity_changes_for_required_dimensions(self):
        adapter = WorkerAdapter.__new__(WorkerAdapter)
        adapter.hamiltonian_fingerprint = "ham-a"
        adapter.worker_source_hash = "worker-a"
        adapter.run_tag = "run-a"
        adapter.timing_repetition_id = "rep-a"
        task = {"threads": 4, "expected_signature": "sub-a", "protocol_version": "v1",
                "solver_settings": {"tol": 1e-9}}
        base = adapter._cache_identity(task)
        for field, value in (("hamiltonian_fingerprint", "ham-b"),
                             ("worker_source_hash", "worker-b"),
                             ("run_identifier", "run-b"),
                             ("timing_repetition_identifier", "rep-b")):
            changed = dict(base)
            changed[field] = value
            self.assertNotEqual(base, changed)
        self.assertNotEqual(base, adapter._cache_identity(dict(task, expected_signature="sub-b")))
        self.assertNotEqual(base, adapter._cache_identity(dict(task, threads=2)))
        self.assertNotEqual(base, adapter._cache_identity(dict(task, fresh_retry_identifier="retry-1")))

    def test_failed_status_is_not_upgraded_by_measurement_file(self):
        adapter = WorkerAdapter.__new__(WorkerAdapter)
        adapter.hamiltonian_fingerprint = "ham-a"
        adapter.worker_source_hash = "worker-a"
        adapter.run_tag = "run-a"
        adapter.timing_repetition_id = "rep-a"
        adapter.output_root = Path(tempfile.mkdtemp())
        task = {"threads": 1, "expected_signature": "sub-a", "expected_dimension": 1,
                "protocol_version": "v1", "solver_settings": {}}
        identity = adapter._cache_identity(task)
        import hashlib
        key = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
        directory = adapter.output_root / "raw" / key
        directory.mkdir(parents=True)
        (directory / "measurement.json").write_text(json.dumps({"determinant_dimension": 1,
                                                                  "subspace_signature": "sub-a",
                                                                  "actual_pyscf_threads": 1}))
        (directory / "status.json").write_text(json.dumps({"status": "failed", "task": {"cache_identity": identity}}))
        saved = adapter._execute(task)
        self.assertEqual(saved["status"], "failed")

    def test_memory_preflight_rejects_before_launch(self):
        adapter = WorkerAdapter.__new__(WorkerAdapter)
        adapter.memory_limit_bytes = 1024
        adapter.last_preflight_reason = None
        subspace = Subspace(((0,),), (0,), (0,))
        self.assertFalse(adapter.memory_feasible(subspace))
        self.assertIn("exceeds limit", adapter.last_preflight_reason)

    def test_completion_does_not_double_count_solver_time(self):
        state = RunState(quantum_submissions=1, total_solver_seconds=3.0,
                         total_worker_wall_seconds=5.0)
        row = calculate_resources(state, 100, 0.0, 0.0, 1.0, 2.0,
                                  sample_ingestion_seconds=0.5)
        self.assertAlmostEqual(row["modeled_completion_seconds"], 8.5)

    def test_controller_exception_retains_elapsed_worker_time(self):
        class RaisingWorker:
            def build_subspace(self, pool, requested_batch, previous_subspace=None):
                return Subspace(((0,),), (0,), (0,))

            def memory_feasible(self, subspace):
                return True

            def solve(self, subspace, processors, pool):
                import time
                time.sleep(0.01)
                raise RuntimeError("synthetic worker failure")

        runner = DDSRunner(SampleProvider([(0,)]), RaisingWorker(), 1,
                           DDSConfig(max_iterations=1), is_valid=lambda sample: True)
        runner.sample(1, "test")
        candidate = runner.build_candidate(1)
        row = runner.solve_candidate(candidate, "test", initial=True)
        self.assertIsNone(row["solver_seconds"])
        self.assertGreaterEqual(row["worker_wall_seconds"], 0.01)


if __name__ == "__main__":
    unittest.main()
