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


if __name__ == "__main__":
    unittest.main()
