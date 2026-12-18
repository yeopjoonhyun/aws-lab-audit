import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from dashboard.build import build, check_public, demo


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

    def test_only_standalone_page_is_published(self):
        with TemporaryDirectory() as folder:
            destination = Path(folder)
            (destination / "demo").mkdir()
            (destination / "demo" / "private.json").write_text("not public")
            out, archive = build(destination)
            with ZipFile(archive) as bundle:
                self.assertEqual(bundle.namelist(), ["index.html"])
                self.assertEqual(bundle.read("index.html"), out.read_bytes())

    def test_unreviewed_fixture_is_rejected(self):
        with patch.object(Path, "read_text", return_value='{"scope": {}}'):
            with self.assertRaisesRegex(ValueError, "Unreviewed"):
                demo()

    def test_public_page_rejects_non_demo_identifiers(self):
        check_public("000000000000")
        for sample in ("123456789012", "arn:aws:lambda", "example.execute-api.local.amazonaws.com",
                       "X-Amz-Signature", "AKIA" + "X" * 16, "/Users/example"):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                check_public(sample)
