import json
import os
import unittest
from unittest.mock import patch

from botocore.exceptions import ClientError

from aws_lab_audit.handler import lambda_handler
from aws_lab_audit.history import new_run


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.run_id = new_run()
        self.enterContext(patch.dict(os.environ, AUDIT_REGION="ap-southeast-2",
                                     AUDIT_PROJECT="test", AUDIT_TABLE="history"))
        self.enterContext(patch("aws_lab_audit.handler.boto3.Session"))
        self.output = self.enterContext(patch("builtins.print"))
        self.enterContext(patch("aws_lab_audit.handler.scan", return_value={
            "scans": {"nat": {"status": "unknown", "error": "AccessDenied"},
                      "eip": {"status": "ok", "resources": ["private-data"]}}
        }))

    def record(self):
        self.output.assert_called_once()
        line = self.output.call_args.args[0]
        self.assertNotIn("private-data", line)
        return json.loads(line)

    @patch("aws_lab_audit.handler.save_report")
    def test_partial_scan(self, save):
        lambda_handler({"run": self.run_id}, None)
        event = self.record()
        self.assertEqual(event["run"], self.run_id)
        self.assertEqual(event["status"], "completed")
        self.assertEqual(event["lookup_errors"], {"nat": "AccessDenied"})
        self.assertGreaterEqual(event["duration_ms"], 0)

    @patch("aws_lab_audit.handler.save_report")
    def test_write_error_reaches_lambda(self, save):
        save.side_effect = ClientError({"Error": {"Code": "AccessDeniedException",
                                                  "Message": "private-data"}}, "PutItem")
        with self.assertRaises(ClientError):
            lambda_handler({"run": self.run_id}, None)
        event = self.record()
        self.assertEqual(event["run"], self.run_id)
        self.assertEqual(event["status"], "failed")
        self.assertEqual(event["stage"], "save")
        self.assertEqual(event["error"], "AccessDeniedException")

    def test_invalid_input_not_logged(self):
        with self.assertRaises(ValueError):
            lambda_handler({"run": "private-data"}, None)
        self.assertIsNone(self.record()["run"])
