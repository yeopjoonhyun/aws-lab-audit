import json
import unittest
from pathlib import Path
from unittest.mock import patch

import boto3
from moto import mock_aws

from aws_lab_audit.handler import lambda_handler
from aws_lab_audit.history import get_report, new_run, recent_runs, save_report

TABLE = "audit-history"
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock_aws())
        self.report = json.loads((EXAMPLES / "partial.json").read_text())
        self.scope = self.report["scope"]
        self.db = boto3.client("dynamodb", region_name=self.scope["region"])
        self.db.create_table(
            TableName=TABLE, BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "scope", "KeyType": "HASH"},
                       {"AttributeName": "run", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": name, "AttributeType": "S"}
                                  for name in ("scope", "run")],
        )

    def test_empty_history(self):
        self.assertEqual(recent_runs(self.db, TABLE, self.scope), [])
        self.assertIsNone(get_report(self.db, TABLE, self.scope, new_run()))

    def test_retry_returns_first_partial_snapshot(self):
        event = {"run": new_run()}
        updated = json.loads((EXAMPLES / "after.json").read_text())
        with patch.dict("os.environ", AUDIT_TABLE=TABLE, AUDIT_REGION=self.scope["region"],
                        AUDIT_PROJECT=self.scope["project"]), patch(
            "aws_lab_audit.handler.scan", side_effect=[self.report, updated],
        ):
            self.assertEqual(lambda_handler(event, None), self.report)
            self.assertEqual(lambda_handler(event, None), self.report)
        self.assertEqual(recent_runs(self.db, TABLE, self.scope), [event["run"]])
        self.assertEqual(get_report(self.db, TABLE, self.scope, event["run"]), self.report)

    def test_latest_first_and_scope_isolation(self):
        runs = sorted([new_run(), new_run(), new_run()], reverse=True)
        for run in runs:
            save_report(self.db, TABLE, run, self.report)
        other = {**self.scope, "project": "demo#other"}
        self.assertEqual(recent_runs(self.db, TABLE, self.scope, 2), runs[:2])
        self.assertEqual(recent_runs(self.db, TABLE, other), [])
        self.assertIsNone(get_report(self.db, TABLE, other, runs[0]))

    def test_expired_first_page_does_not_hide_next_run(self):
        older, newest = sorted([new_run(), new_run()])
        for run in (older, newest):
            save_report(self.db, TABLE, run, self.report)
        item = next(row for row in self.db.scan(TableName=TABLE)["Items"] if row["run"]["S"] == newest)
        item["expires_at"] = {"N": "1"}
        self.db.put_item(TableName=TABLE, Item=item)
        self.assertIsNone(get_report(self.db, TABLE, self.scope, newest))
        self.assertEqual(recent_runs(self.db, TABLE, self.scope, 1), [older])

    def test_oversize_utf8_report_is_not_truncated(self):
        self.report["scans"]["ebs"]["resources"][0]["evidence"] = "가" * 120000
        with self.assertRaisesRegex(ValueError, "350 KiB"):
            save_report(self.db, TABLE, new_run(), self.report)
        self.assertEqual(recent_runs(self.db, TABLE, self.scope), [])

    def test_storage_failure_propagates(self):
        with self.assertRaises(self.db.exceptions.ResourceNotFoundException):
            save_report(self.db, "missing-table", new_run(), self.report)

    @patch.dict("os.environ", AUDIT_TABLE=TABLE)
    @patch("aws_lab_audit.handler.scan")
    def test_storage_requires_run_without_scope_override(self, scan):
        for event in ({}, {"run": None}, {"run": "bad"}, {"run": new_run(), "project": "other"}):
            with self.subTest(event=event), self.assertRaises(ValueError):
                lambda_handler(event, None)
        scan.assert_not_called()
