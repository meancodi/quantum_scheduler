import unittest

from experiments.demand_driven_sampling.source_code.benchmark import STRATEGIES
from experiments.demand_driven_sampling.source_code.literature_baselines import (
    IBMWorkflowInspiredRunner,
    PolluxInspiredRunner,
    QonductorInspiredRunner,
)


class LiteratureBaselineTests(unittest.TestCase):
    def test_all_three_registered(self):
        self.assertIn("qonductor_inspired_allocation", STRATEGIES)
        self.assertIn("ibm_sqd_workflow_inspired", STRATEGIES)
        self.assertIn("pollux_progress_inspired", STRATEGIES)

    def test_policy_objects_do_not_receive_reference_energy(self):
        for policy in (QonductorInspiredRunner, IBMWorkflowInspiredRunner,
                       PolluxInspiredRunner):
            self.assertFalse(any("reference" in name.lower()
                                 for name in vars(policy)))

    def test_four_dds_variants_remain_registered(self):
        self.assertEqual(
            {"dds_basic", "dds_sampling", "dds_batch", "dds_full"}
            .intersection(STRATEGIES),
            {"dds_basic", "dds_sampling", "dds_batch", "dds_full"},
        )

    def test_tuned_parameters_match_development_freeze(self):
        self.assertEqual(QonductorInspiredRunner.quantum_chunk, 5000)
        self.assertEqual(QonductorInspiredRunner.expansion_factor, 1.25)
        self.assertEqual(IBMWorkflowInspiredRunner.quantum_stage_shots, 5000)
        self.assertEqual(IBMWorkflowInspiredRunner.batch_growth, 1.5)
        self.assertEqual(IBMWorkflowInspiredRunner.classical_processors, 1)
        self.assertEqual(PolluxInspiredRunner.sample_chunk, 5000)
        self.assertEqual(PolluxInspiredRunner.max_processors, 2)


if __name__ == "__main__":
    unittest.main()
