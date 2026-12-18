import unittest

from dashboard.build import demo


class DashboardTest(unittest.TestCase):
    def test_demo_pairs_cover_every_run_in_order(self):
        data = demo()
        self.assertEqual(len(data["runs"]), 4)
        self.assertEqual(set(data["pairs"]), {"0-1", "0-2", "0-3", "1-2", "1-3", "2-3"})
        times = [run["report"]["scanned_at"] for run in data["runs"]]
        self.assertEqual(times, sorted(set(times)))

    def test_failed_lookup_is_never_rendered_as_a_disappearance(self):
        pairs = demo()["pairs"]
        for key in ("0-2", "1-2", "2-3"):
            eip = pairs[key]["eip"]
            self.assertEqual(eip["status"], "unknown")
            self.assertNotIn("no_longer_visible", eip)
        self.assertEqual(len(pairs["0-3"]["eip"]["no_longer_visible"]), 1)
