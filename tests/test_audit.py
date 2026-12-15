import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import boto3
from botocore.exceptions import EndpointConnectionError
from botocore.stub import Stubber

from aws_lab_audit.audit import compare, scan
from aws_lab_audit.handler import lambda_handler
from aws_lab_audit.cli import _read, main


REGION = "ap-southeast-2"
PROJECT = "test-project"
FILTERS = [{"Name": "tag:Project", "Values": [PROJECT]}]
NAT_FILTER = [*FILTERS, {"Name": "state", "Values": ["pending", "available", "deleting"]}]
ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def tags(project=PROJECT):
    return [{"Key": "Project", "Value": project}]


class ScanExitCodeTest(unittest.TestCase):
    def test_failed_report_write_leaves_path_available_for_retry(self):
        report = _read(EXAMPLES / "before.json")

        def interrupted_write(_report, stream, **_options):
            stream.write('{"schema_version":')
            raise OSError("simulated disk write failure")

        with (
            TemporaryDirectory() as directory,
            patch("aws_lab_audit.cli.boto3.Session"),
            patch("aws_lab_audit.cli.scan", return_value=report),
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            output = Path(directory) / "scan.json"
            args = ["scan", "--region", REGION, "--project", PROJECT, "--output", str(output)]
            with patch("aws_lab_audit.cli.json.dump", side_effect=interrupted_write):
                self.assertEqual(main(args), 1)
            self.assertFalse(output.exists())
            self.assertEqual(main(args), 0)
            self.assertEqual(_read(output), report)

    def test_scan_preserves_an_existing_report(self):
        with (
            TemporaryDirectory() as directory,
            patch("aws_lab_audit.cli.boto3.Session"),
            patch("aws_lab_audit.cli.scan", return_value=_read(EXAMPLES / "after.json")),
            redirect_stderr(StringIO()),
        ):
            output = Path(directory) / "scan.json"
            prior = (EXAMPLES / "before.json").read_bytes()
            output.write_bytes(prior)
            args = ["scan", "--region", REGION, "--project", PROJECT, "--output", str(output)]
            self.assertEqual(main(args), 1)
            self.assertEqual(output.read_bytes(), prior)

    def test_scan_exit_codes_and_saved_reports(self):
        with_review = _read(EXAMPLES / "before.json")
        without_review = _read(EXAMPLES / "after.json")
        incomplete = deepcopy(with_review)
        incomplete["scans"]["eip"] = {
            "status": "unknown", "error": "UnauthorizedOperation", "resources": [],
        }
        cases = (
            ("default with review", with_review, [], 0),
            ("flag with review", with_review, ["--fail-on-review"], 3),
            ("flag with only retained or connected resources", without_review, ["--fail-on-review"], 0),
            ("flag with review and failed lookup", incomplete, ["--fail-on-review"], 2),
        )
        for name, report, options, expected in cases:
            with self.subTest(name=name), TemporaryDirectory() as directory:
                output = Path(directory) / "scan.json"
                args = [
                    "scan", "--region", REGION, "--project", PROJECT, "--output", str(output),
                    *options,
                ]
                with (
                    patch("aws_lab_audit.cli.boto3.Session"),
                    patch("aws_lab_audit.cli.scan", return_value=report),
                    redirect_stdout(StringIO()),
                ):
                    self.assertEqual(main(args), expected)
                self.assertEqual(_read(output), report)


class HandlerTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("AUDIT_TABLE", None)

    @patch("aws_lab_audit.handler.boto3.Session")
    def test_disallows_request_scope_overrides(self, session):
        for event in (None, [], {"project": "other"}, {"region": "other"}, {"account_id": "other"}):
            with self.subTest(event=event), self.assertRaises(ValueError):
                lambda_handler(event, None)
        session.assert_not_called()

    @patch("aws_lab_audit.handler.boto3.Session")
    def test_requires_configured_scope(self, session):
        for env in ({}, {"AUDIT_REGION": REGION}, {"AUDIT_REGION": " ", "AUDIT_PROJECT": PROJECT}):
            with patch.dict("os.environ", env, clear=True), self.assertRaises(RuntimeError):
                lambda_handler({}, None)
        session.assert_not_called()

    @patch.dict("os.environ", AUDIT_REGION=REGION, AUDIT_PROJECT=PROJECT)
    @patch("aws_lab_audit.handler.boto3.Session")
    def test_identity_outage_stops_before_ec2(self, session):
        client = session.return_value.client
        client.return_value.get_caller_identity.side_effect = EndpointConnectionError(
            endpoint_url="https://sts.example.invalid",
        )
        with self.assertRaises(EndpointConnectionError):
            lambda_handler({}, None)
        client.assert_called_once_with("sts", region_name=REGION)


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("AUDIT_TABLE", None)
        session = boto3.Session(
            aws_access_key_id="test-access",
            aws_secret_access_key="test-secret",
            region_name=REGION,
        )
        self.sts = Stubber(session.client("sts"))
        self.ec2 = Stubber(session.client("ec2"))
        self.enterContext(self.sts)
        self.enterContext(self.ec2)
        self.addCleanup(self.sts.assert_no_pending_responses)
        self.addCleanup(self.ec2.assert_no_pending_responses)
        self.sts.add_response(
            "get_caller_identity",
            {"Account": "000000000000"},
            {},
        )
        self.session = Mock()
        def client(service_name, *, region_name):
            self.assertEqual(region_name, REGION)
            return {"sts": self.sts.client, "ec2": self.ec2.client}[service_name]

        self.session.client.side_effect = client

    @patch.dict("os.environ", AUDIT_REGION=REGION, AUDIT_PROJECT=PROJECT)
    def test_recovery_does_not_invent_an_eip_change(self):
        # A complete baseline, a failed lookup, then the same address seen again.
        for _ in range(2):
            self.sts.add_response("get_caller_identity", {"Account": "000000000000"}, {})
        address = {"AllocationId": "eipalloc-demo", "Tags": tags()}
        for failed in (False, True, False):
            self.ec2.add_response("describe_volumes", {"Volumes": []}, {"Filters": FILTERS})
            if failed:
                self.ec2.add_client_error(
                    "describe_addresses", service_error_code="AccessDenied",
                    expected_params={"Filters": FILTERS},
                )
            else:
                self.ec2.add_response(
                    "describe_addresses", {"Addresses": [address]}, {"Filters": FILTERS},
                )
            self.ec2.add_response("describe_nat_gateways", {"NatGateways": []}, {"Filter": NAT_FILTER})
            self.ec2.add_response("describe_images", {"Images": []}, {"Owners": ["self"]})
            self.ec2.add_response(
                "describe_snapshots", {"Snapshots": []}, {"OwnerIds": ["self"], "Filters": FILTERS},
            )

        with patch("boto3.Session", return_value=self.session):
            baseline, outage, recovered = [lambda_handler({}, None) for _ in range(3)]
        for before, after in ((baseline, outage), (outage, recovered)):
            change = compare(before, after)["eip"]
            self.assertEqual(change["status"], "unknown")
            self.assertNotIn("added", change)
            self.assertNotIn("no_longer_visible", change)
        result = compare(baseline, recovered)["eip"]
        self.assertEqual(result["added"], [])
        self.assertEqual(result["no_longer_visible"], [])
        self.assertEqual([r["id"] for r in result["unchanged"]], ["eipalloc-demo"])
        self.assertEqual(result["unchanged"][0]["status"], "review")

    def test_lambda_matches_cli_when_one_lookup_fails(self):
        # Both entry points consume the same simulated EC2 responses.
        self.sts.add_response("get_caller_identity", {"Account": "000000000000"}, {})
        for _ in range(2):
            self.ec2.add_response(
                "describe_volumes",
                {"Volumes": [{"VolumeId": "vol-a", "State": "available", "Tags": tags()}]},
                {"Filters": FILTERS},
            )
            self.ec2.add_client_error(
                "describe_addresses", service_error_code="AccessDenied",
                expected_params={"Filters": FILTERS},
            )
            self.ec2.add_response("describe_nat_gateways", {"NatGateways": []}, {"Filter": NAT_FILTER})
            self.ec2.add_response("describe_images", {"Images": []}, {"Owners": ["self"]})
            self.ec2.add_response(
                "describe_snapshots", {"Snapshots": []}, {"OwnerIds": ["self"], "Filters": FILTERS},
            )

        with TemporaryDirectory() as directory, patch("boto3.Session", return_value=self.session):
            path = Path(directory) / "cli.json"
            with redirect_stdout(StringIO()):
                code = main(["scan", "--region", REGION, "--project", PROJECT,
                             "--output", str(path), "--fail-on-review"])
            self.assertEqual(code, 2)
            cli = _read(path)
            with patch.dict("os.environ", AUDIT_REGION=REGION, AUDIT_PROJECT=PROJECT):
                result = json.loads(json.dumps(lambda_handler({}, None)))

        self.assertEqual(result.keys(), cli.keys())
        for field in ("scope", "schema_version", "scans"):
            self.assertEqual(result[field], cli[field])
        self.assertEqual(result["scans"]["ebs"]["resources"][0]["status"], "review")
        self.assertEqual(result["scans"]["eip"], {
            "status": "unknown", "error": "AccessDenied", "resources": [],
        })
        self.assertEqual(result["scans"]["nat"], {"status": "ok", "resources": []})

    def test_scans_all_volume_pages_and_classifies_resources(self):
        self.ec2.add_response(
            "describe_volumes",
            {
                "Volumes": [
                    {"VolumeId": "vol-a", "State": "available", "Tags": tags(), "Size": 8},
                    {"VolumeId": "vol-b", "State": "available", "Tags": tags("other")},
                ],
                "NextToken": "next-page",
            },
            {"Filters": FILTERS},
        )
        self.ec2.add_response(
            "describe_volumes",
            {"Volumes": [{
                "VolumeId": "vol-c", "State": "available",
                "Tags": [*tags(), {"Key": "Keep", "Value": "true"}],
            }]},
            {"Filters": FILTERS, "NextToken": "next-page"},
        )
        self.ec2.add_response(
            "describe_addresses",
            {"Addresses": [
                {"AllocationId": "eipalloc-a", "Tags": tags(), "NetworkInterfaceId": "eni-a"},
                {"AllocationId": "eipalloc-b", "Tags": tags()},
            ]},
            {"Filters": FILTERS},
        )
        self.ec2.add_response(
            "describe_nat_gateways",
            {"NatGateways": [
                {"NatGatewayId": "nat-a", "State": "available", "Tags": tags(),
                 "ConnectivityType": "public"},
                {"NatGatewayId": "nat-b", "State": "pending", "Tags": tags()},
                {"NatGatewayId": "nat-c", "State": "available",
                 "Tags": [*tags(), {"Key": "Keep", "Value": "TRUE"}]},
                {"NatGatewayId": "nat-d", "State": "available", "Tags": tags("other")},
            ]},
            {"Filter": NAT_FILTER},
        )
        self.ec2.add_response(
            "describe_images",
            {"Images": [{
                "ImageId": "ami-a", "Name": "lab-image",
                "BlockDeviceMappings": [
                    {"DeviceName": "/dev/xvda", "Ebs": {"SnapshotId": "snap-b"}},
                    {"DeviceName": "/dev/sdb", "VirtualName": "ephemeral0"},
                ],
            }]},
            {"Owners": ["self"]},
        )
        self.ec2.add_response(
            "describe_snapshots",
            {"Snapshots": [
                {"SnapshotId": "snap-a", "State": "completed", "VolumeSize": 1, "Tags": tags()},
                {"SnapshotId": "snap-b", "State": "completed", "VolumeSize": 1, "Tags": tags()},
                {"SnapshotId": "snap-c", "State": "pending", "VolumeSize": 1, "Tags": tags()},
                {"SnapshotId": "snap-d", "State": "completed", "VolumeSize": 1,
                 "Tags": [*tags(), {"Key": "Keep", "Value": "true"}]},
                {"SnapshotId": "snap-e", "State": "completed", "Tags": tags("other")},
            ]},
            {"OwnerIds": ["self"], "Filters": FILTERS},
        )

        snapshot = scan(self.session, REGION, PROJECT)
        self.assertEqual(snapshot["schema_version"], 3)
        self.assertEqual(snapshot["scope"]["account_id"], "000000000000")
        self.assertEqual(
            {row["id"]: row["status"] for row in snapshot["scans"]["ebs"]["resources"]},
            {"vol-a": "review", "vol-c": "retained"},
        )
        self.assertEqual(
            {row["id"]: row["status"] for row in snapshot["scans"]["eip"]["resources"]},
            {"eipalloc-a": "in_use", "eipalloc-b": "review"},
        )
        self.assertEqual(
            {row["id"]: row["status"] for row in snapshot["scans"]["nat"]["resources"]},
            {"nat-a": "review", "nat-b": "unknown", "nat-c": "retained"},
        )
        snapshots = {row["id"]: row for row in snapshot["scans"]["snapshot"]["resources"]}
        self.assertEqual(
            {key: row["status"] for key, row in snapshots.items()},
            {"snap-a": "review", "snap-b": "in_use", "snap-c": "unknown", "snap-d": "retained"},
        )
        self.assertIn("AMI=ami-a", snapshots["snap-b"]["evidence"])

    def test_does_not_publish_partial_scan_as_complete(self):
        self.ec2.add_response(
            "describe_volumes",
            {"Volumes": [{"VolumeId": "vol-a", "State": "available", "Tags": tags()}],
             "NextToken": "next-page"},
            {"Filters": FILTERS},
        )
        self.ec2.add_client_error(
            "describe_volumes", service_error_code="UnauthorizedOperation",
            expected_params={"Filters": FILTERS, "NextToken": "next-page"},
        )
        self.ec2.add_response("describe_addresses", {"Addresses": []}, {"Filters": FILTERS})
        self.ec2.add_client_error(
            "describe_nat_gateways", service_error_code="UnauthorizedOperation",
            expected_params={"Filter": NAT_FILTER},
        )
        # Without AMI data a snapshot cannot be called safe to delete.
        self.ec2.add_client_error(
            "describe_images", service_error_code="UnauthorizedOperation",
            expected_params={"Owners": ["self"]},
        )

        snapshot = scan(self.session, REGION, PROJECT)
        self.assertEqual(
            snapshot["scans"]["ebs"],
            {"status": "unknown", "error": "UnauthorizedOperation", "resources": []},
        )
        self.assertEqual(snapshot["scans"]["eip"]["status"], "ok")
        self.assertEqual(snapshot["scans"]["nat"]["status"], "unknown")
        self.assertEqual(snapshot["scans"]["snapshot"]["status"], "unknown")


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.before = _read(EXAMPLES / "before.json")
        self.after = _read(EXAMPLES / "after.json")

    def test_compare_rejects_unsupported_report_versions(self):
        for version in ([], {}, True, 3.0, "3", None, 99):
            with self.subTest(version=version):
                invalid = {**self.after, "schema_version": version}
                with self.assertRaisesRegex(ValueError, "이전 보고서.*지원하지 않는"):
                    compare(invalid, self.after)
                with self.assertRaisesRegex(ValueError, "이후 보고서.*지원하지 않는"):
                    compare(self.before, invalid)

    def test_compare_reports_the_problem_file_for_invalid_input(self):
        cases = (
            (b'{\n  "schema_version":\n}', ("invalid.json", "줄 3, 열 1")),
            (b"\xff", ("invalid.json", "UTF-8")),
            (json.dumps({**self.after, "schema_version": []}).encode(), ("이후 보고서",)),
        )
        with TemporaryDirectory() as directory:
            invalid = Path(directory) / "invalid.json"
            for contents, messages in cases:
                with self.subTest(messages=messages), redirect_stderr(StringIO()) as errors:
                    invalid.write_bytes(contents)
                    self.assertEqual(main(["compare", str(EXAMPLES / "before.json"), str(invalid)]), 1)
                    for message in messages:
                        self.assertIn(message, errors.getvalue())

    def test_compare_exit_codes_use_the_later_report(self):
        incomplete_earlier = deepcopy(self.before)
        incomplete_earlier["scans"]["eip"] = {
            "status": "unknown", "error": "UnauthorizedOperation", "resources": [],
        }
        cases = (
            ("default with review", self.before, self.before, [], 0),
            ("unchanged review", self.before, self.before, ["--fail-on-review"], 3),
            ("new review", self.after, self.before, ["--fail-on-review"], 3),
            ("review only in first report", self.before, self.after, ["--fail-on-review"], 0),
            ("review with failed earlier lookup", incomplete_earlier, self.before, ["--fail-on-review"], 2),
        )
        with TemporaryDirectory() as directory:
            before_path = Path(directory) / "before.json"
            after_path = Path(directory) / "after.json"
            for name, before, after, options, expected in cases:
                with self.subTest(name=name), redirect_stdout(StringIO()) as output:
                    before_path.write_text(json.dumps(before), encoding="utf-8")
                    after_path.write_text(json.dumps(after), encoding="utf-8")
                    self.assertEqual(
                        main(["compare", str(before_path), str(after_path), *options]), expected,
                    )
                    self.assertIn("AWS 정리 전후 비교", output.getvalue())

    def test_json_comparison_returns_structured_results_for_each_exit_code(self):
        incomplete = deepcopy(self.after)
        incomplete["scans"]["eip"] = {
            "status": "unknown", "error": "AccessDenied", "resources": [],
        }
        cases = (
            ("cleaned", self.after, 0),
            ("review remains", self.before, 3),
            ("incomplete lookup", incomplete, 2),
        )
        before_path = EXAMPLES / "before.json"
        with TemporaryDirectory() as directory:
            after_path = Path(directory) / "after.json"
            for name, report, expected in cases:
                with self.subTest(name=name), redirect_stdout(StringIO()) as output:
                    after_path.write_text(json.dumps(report), encoding="utf-8")
                    self.assertEqual(main([
                        "compare", "--json", "--fail-on-review", str(before_path), str(after_path),
                    ]), expected)
                    self.assertEqual(json.loads(output.getvalue()), {
                        "report_schema_version": self.before["schema_version"],
                        "scope": self.before["scope"],
                        "changes": compare(self.before, report),
                    })

    def test_partial_lookup_preserves_review_and_completed_comparisons(self):
        with redirect_stdout(StringIO()) as output:
            code = main([
                "compare", "--json", "--fail-on-review",
                str(EXAMPLES / "before.json"), str(EXAMPLES / "partial.json"),
            ])
        self.assertEqual(code, 2)
        changes = json.loads(output.getvalue())["changes"]
        self.assertEqual(changes["eip"], {
            "status": "unknown", "before": "ok", "after": "AccessDenied",
        })
        reviews = [
            row["id"] for row in changes["ebs"]["unchanged"] if row["status"] == "review"
        ]
        self.assertEqual(reviews, ["vol-demo-unused"])
        self.assertEqual(
            [row["id"] for row in changes["nat"]["no_longer_visible"]], ["nat-demo-unused"],
        )

    def test_only_reports_disappearance_and_retention_in_selected_scope(self):
        result = compare(self.before, self.after)
        self.assertEqual([r["id"] for r in result["ebs"]["no_longer_visible"]], ["vol-demo-unused"])
        self.assertEqual([r["id"] for r in result["ebs"]["unchanged"]], ["vol-demo-retained"])
        self.assertEqual(len(result["eip"]["no_longer_visible"]), 1)
        self.assertEqual([r["id"] for r in result["nat"]["no_longer_visible"]], ["nat-demo-unused"])
        self.assertEqual(
            [r["id"] for r in result["snapshot"]["no_longer_visible"]], ["snap-demo-unused"],
        )
        self.assertEqual([r["id"] for r in result["snapshot"]["unchanged"]], ["snap-demo-ami"])

    def test_older_report_versions_still_compare(self):
        for folder, kinds in (("evidence", {"ebs", "eip"}),
                              ("evidence/nat", {"ebs", "eip", "nat"})):
            with self.subTest(folder=folder):
                before = _read(ROOT / "docs" / folder / "before.json")
                after = _read(ROOT / "docs" / folder / "after.json")
                self.assertEqual(set(compare(before, after)), kinds)

    def test_mixed_versions_are_rejected(self):
        old = _read(ROOT / "docs" / "evidence" / "after.json")
        old["scope"] = deepcopy(self.before["scope"])
        with self.assertRaisesRegex(ValueError, "형식이 다른"):
            compare(old, self.after)

    def test_current_version_requires_snapshot_scan(self):
        del self.after["scans"]["snapshot"]
        with self.assertRaisesRegex(ValueError, "점검 결과가 모두 필요"):
            compare(self.before, self.after)

    def test_unknown_source_does_not_report_removed_resources(self):
        self.after["scans"]["eip"] = {
            "status": "unknown", "error": "AccessDenied", "resources": [],
        }
        result = compare(self.before, self.after)
        self.assertEqual(result["eip"], {
            "status": "unknown", "before": "ok", "after": "AccessDenied",
        })
        self.assertEqual(result["ebs"]["status"], "ok")

    def test_each_scope_field_must_match(self):
        for key in self.after["scope"]:
            with self.subTest(key=key):
                after = deepcopy(self.after)
                after["scope"][key] += "-other"
                with self.assertRaisesRegex(ValueError, "같은 AWS 계정"):
                    compare(self.before, after)

    def test_missing_scan_is_rejected(self):
        del self.after["scans"]["ebs"]
        with self.assertRaisesRegex(ValueError, "점검 결과가 모두 필요"):
            compare(self.before, self.after)

    def test_detects_added_and_changed_resources(self):
        changed = self.after["scans"]["ebs"]["resources"][0]
        changed.update(status="in_use", evidence="State=in-use")
        self.after["scans"]["ebs"]["resources"].append({
            "id": "vol-new", "status": "review", "evidence": "State=available",
        })
        result = compare(self.before, self.after)
        self.assertEqual(result["ebs"]["added"][0]["id"], "vol-new")
        self.assertEqual(result["ebs"]["changed"][0]["before"]["status"], "retained")
        self.assertEqual(result["ebs"]["changed"][0]["after"]["status"], "in_use")


if __name__ == "__main__":
    unittest.main()
