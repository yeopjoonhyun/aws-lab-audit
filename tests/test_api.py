import json
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from aws_lab_audit.api import ROUTES, lambda_handler


def request(route, scopes=("audit/read",), groups="[]", body=None):
    jwt = {"claims": {"token_use": "access", "cognito:groups": groups}, "scopes": list(scopes)}
    return {"routeKey": route, "requestContext": {"authorizer": {"jwt": jwt}},
            "body": json.dumps(body or {})}


@patch.dict("os.environ", AUDIT_REGION="ap-southeast-2", AUDIT_PROJECT="demo",
            AUDIT_TABLE="history", SCAN_FUNCTION="scan")
@patch("aws_lab_audit.api.boto3.client")
class ApiTest(unittest.TestCase):
    def test_missing_authorization(self, client):
        for route in ROUTES:
            self.assertEqual(lambda_handler({"routeKey": route}, None)["statusCode"], 401)
        client.assert_not_called()

    def test_read_only_cannot_scan(self, client):
        for scopes, groups in [(["audit/read"], "[operators]"), (["audit/scan"], "[notoperators]")]:
            event = request("POST /scans", scopes, groups)
            self.assertEqual(lambda_handler(event, None)["statusCode"], 403)
        client.assert_not_called()

    def test_scope_override(self, client):
        for key in ("region", "project", "account_id", "scope", "run"):
            for route in ROUTES:
                event = request(route, ["audit/read", "audit/scan"], "[operators]", {key: "other"})
                self.assertEqual(lambda_handler(event, None)["statusCode"], 400)
        event = request("GET /runs")
        event["rawQueryString"] = "project=other"
        self.assertEqual(lambda_handler(event, None)["statusCode"], 400)
        client.assert_not_called()

    def test_approved_operator(self, client):
        client.return_value.invoke.return_value = {"Payload": BytesIO(b'{"schema_version":3}')}
        event = request("POST /scans", ["audit/scan"], "[operators]")
        self.assertEqual(lambda_handler(event, None)["statusCode"], 200)
        call = client.return_value.invoke.call_args.kwargs
        self.assertEqual(call["FunctionName"], "scan")
        self.assertEqual(set(json.loads(call["Payload"])), {"run"})

    def test_read_scope_comes_from_runtime(self, client):
        context = SimpleNamespace(invoked_function_arn="arn:aws:lambda:ap-southeast-2:000000000000:function:test")
        client.return_value.query.return_value = {"Items": []}
        result = lambda_handler(request("GET /runs"), context)
        self.assertEqual(json.loads(result["body"]), {"runs": []})
        query = client.return_value.query.call_args.kwargs
        self.assertEqual(query["ExpressionAttributeValues"][":scope"]["S"], "000000000000#ap-southeast-2#demo")
