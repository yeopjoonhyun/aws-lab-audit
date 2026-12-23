import unittest

from experiments.monthly_cost import estimate, measure_logs


class MonthlyCostTests(unittest.TestCase):
    def test_round_before_averaging(self):
        costs = estimate(2, [1000, 3000], [1023, 4097], 0)
        self.assertAlmostEqual(costs["requests"], 6 * 0.00000071 + 6 * 0.0000001425, places=12)
        self.assertAlmostEqual(costs["lambda"], 0.0000004 + 0.0000166667, places=12)

    def test_alarm_independent_of_traffic(self):
        self.assertEqual(sum(estimate(0, [1], [1], 0).values()), 0.10)
        self.assertEqual(sum(estimate(0, [1], [1], 0, alarm=False).values()), 0)

    def test_missing_samples_rejected(self):
        with self.assertRaises(ValueError):
            estimate(30, [10, 20], [100], 120)

    def test_recreated_log_group(self):
        events = [{"logStreamName": run, "message": msg}
                  for run in ("old", "new")
                  for msg in ('{"run":"' + run + '"}', "REPORT Billed Duration: 42 ms")]
        self.assertEqual(measure_logs(events, {"new"}), measure_logs(events[2:], {"new"}))
        with self.assertRaises(ValueError):
            measure_logs(events[:-1], {"new"})
        with self.assertRaises(ValueError):
            measure_logs(events + events, {"new"})
