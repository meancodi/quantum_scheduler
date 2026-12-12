import unittest

from experiments.multi_job_dds.source_code.replay import load_group
from experiments.multi_job_dds.source_code.scheduler import MultiJobScheduler


class MultiJobSchedulerTests(unittest.TestCase):
    def test_two_job_smoke_has_independent_completed_jobs(self):
        traces = load_group(("hf_sto", "h12_sto"), 7, "dds_fifo")
        result = MultiJobScheduler("dds_fifo").run(traces)
        self.assertEqual(result["completed_jobs"], 2)
        self.assertEqual(len(result["jobs"]), 2)
        self.assertGreater(result["makespan_seconds"], 0.0)

    def test_no_processor_or_memory_oversubscription(self):
        traces = load_group(("hf_sto", "n2_stretched_sto", "c2h2_sto", "h12_sto"),
                            11, "dds_full")
        result = MultiJobScheduler("dds_cmp").run(traces)
        intervals = result["classical_intervals"]
        for row in intervals:
            active = [other for other in intervals
                      if other["start"] <= row["start"] < other["end"]]
            self.assertLessEqual(sum(other["processors"] for other in active), 8)
            self.assertLessEqual(sum(other["memory_bytes"] for other in active), 8 * 1024**3)

    def test_quantum_precedes_each_classical_action_and_no_duplicate_shots(self):
        traces = load_group(("c2h2_sto", "h12_sto"), 7, "dds_full")
        result = MultiJobScheduler("dds_fair").run(traces)
        for job in result["jobs"]:
            previous = 0
            for row in job["history"]:
                self.assertGreaterEqual(row["cumulative_shots"], previous)
                self.assertLessEqual(row["quantum_end_seconds"], row["classical_start_seconds"])
                previous = row["cumulative_shots"]

    def test_fair_and_cmp_terminate_without_starvation(self):
        traces = load_group(("hf_sto", "n2_stretched_sto", "c2h2_sto", "h12_sto"),
                            7, "dds_full")
        for strategy in ("dds_fair", "dds_cmp"):
            result = MultiJobScheduler(strategy).run(traces)
            self.assertEqual(result["completed_jobs"], 4)
            self.assertTrue(all(job["history"] for job in result["jobs"]))

    def test_isolated_dds_fifo_is_serial_for_one_job(self):
        trace = load_group(("hf_sto",), 7, "dds_full")
        result = MultiJobScheduler("dds_fifo").run(trace)
        job = result["jobs"][0]
        expected = sum(row["quantum_seconds"] + row["classical_seconds"]
                       for row in job["history"])
        self.assertAlmostEqual(job["response_seconds"], expected, places=8)
        for decision in result["decisions"]:
            self.assertNotIn("reference_energy", decision)


if __name__ == "__main__":
    unittest.main()
