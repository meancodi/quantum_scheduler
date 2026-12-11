import unittest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
if str(HERE) not in sys.path: sys.path.insert(0, str(HERE))
from source_code.strategies import (CPUAdaptiveScheduler, FIFOScheduler, IBMWorkflowScheduler,
                                    MarginalProgressScheduler, PolluxInspiredScheduler,
                                    QonductorScheduler, StageBalancedScheduler)

class SchedulerTests(unittest.TestCase):
    def test_fifo_has_fixed_policy_name_and_action(self):
        self.assertEqual(FIFOScheduler.name, "tuned_fixed_fifo")
        self.assertEqual(FIFOScheduler().choose(type("J", (), {"history": []})(), 4).additional_shots, 500)

    def test_proposed_policy_has_no_reference_energy_attribute(self):
        self.assertFalse(any("reference" in name.lower() for name in vars(MarginalProgressScheduler())))

    def test_all_seven_strategies_are_available(self):
        policies = [FIFOScheduler, StageBalancedScheduler, CPUAdaptiveScheduler,
                    QonductorScheduler, IBMWorkflowScheduler, PolluxInspiredScheduler,
                    MarginalProgressScheduler]
        self.assertEqual(len({policy.name for policy in policies}), 7)

if __name__ == "__main__": unittest.main()
