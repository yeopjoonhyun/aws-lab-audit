import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import boto3
from moto import mock_aws

from aws_lab_audit.cli import main
from aws_lab_audit.handler import lambda_handler
from aws_lab_audit.history import compare_runs, get_report, new_run, recent_runs, save_report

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

    def test_compare_runs_matches_cli_even_on_partial_failure(self):
        base = EXAMPLES / "before.json"
        first = new_run()
        save_report(self.db, TABLE, first, json.loads(base.read_text()))
        for filename, code in (("after.json", 0), ("before.json", 3), ("partial.json", 2)):
            with self.subTest(filename=filename):
                path = EXAMPLES / filename
                second = new_run()
                save_report(self.db, TABLE, second, json.loads(path.read_text()))
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(main([
                        "compare", "--json", "--fail-on-review", str(base), str(path),
                    ]), code)
                result = compare_runs(self.db, TABLE, self.scope, first, second)
                self.assertEqual(result, json.loads(output.getvalue()))

    def test_compare_runs_does_not_follow_ids_into_other_scopes(self):
        first = new_run()
        save_report(self.db, TABLE, first, self.report)
        for key in ("account_id", "region", "project"):
            with self.subTest(key=key):
                second = new_run()
                other = {**self.scope, key: "other"}
                save_report(self.db, TABLE, second, {**self.report, "scope": other})
                with self.assertRaises(LookupError):
                    compare_runs(self.db, TABLE, self.scope, first, second)

    def test_compare_runs_rejects_report_with_mismatched_embedded_scope(self):
        first, second = new_run(), new_run()
        save_report(self.db, TABLE, first, self.report)
        item = self.db.scan(TableName=TABLE)["Items"][0]
        item["run"] = {"S": second}
        item["report"] = {"S": json.dumps({
            **self.report, "scope": {**self.scope, "project": "other"},
        })}
        self.db.put_item(TableName=TABLE, Item=item)
        with self.assertRaisesRegex(ValueError, "Unexpected report scope"):
            compare_runs(self.db, TABLE, self.scope, first, second)

    def test_compare_runs_rejects_same_missing_or_expired_run(self):
        first, second = new_run(), new_run()
        save_report(self.db, TABLE, first, self.report)
        with self.assertRaises(ValueError):
            compare_runs(self.db, TABLE, self.scope, first, first)
        with self.assertRaises(LookupError):
            compare_runs(self.db, TABLE, self.scope, first, second)
        item = self.db.scan(TableName=TABLE)["Items"][0]
        item["run"] = {"S": second}
        item["expires_at"] = {"N": "1"}
        self.db.put_item(TableName=TABLE, Item=item)
        with self.assertRaises(LookupError):
            compare_runs(self.db, TABLE, self.scope, second, first)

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
