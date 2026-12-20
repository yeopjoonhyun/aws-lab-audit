import unittest

from dashboard.operator.serve import settings


class OperatorSettingsTest(unittest.TestCase):
    def setUp(self):
        resources = {
            "aws_cognito_user_pool_domain": {"domain": "lab-audit-dev-aaaaaaaaaaaaaaaa"},
            "aws_cognito_user_pool_client": {"id": "browser", "client_secret": "private"},
            "aws_lambda_function": {"environment": [{"variables": {
                "AUDIT_PROJECT": "demo", "AUDIT_TABLE": "private",
            }}]},
        }
        self.state = {
            "resources": [{"type": key, "instances": [{"attributes": value}]}
                          for key, value in resources.items()],
            "outputs": {
                "endpoint": {"value": "https://demo.execute-api.ap-southeast-2.amazonaws.com"},
                "deploy_role": {"value": "private"},
            },
        }

    def test_exposes_only_browser_settings(self):
        self.assertEqual(settings(self.state), {
            "api": self.state["outputs"]["endpoint"]["value"],
            "client": "browser",
            "domain": "https://lab-audit-dev-aaaaaaaaaaaaaaaa.auth.ap-southeast-2.amazoncognito.com",
            "project": "demo",
        })

    def test_rejects_unexpected_api_origin(self):
        for origin in ["http://localhost", "https://example.com",
                       self.state["outputs"]["endpoint"]["value"] + ".example.com"]:
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                self.state["outputs"]["endpoint"]["value"] = origin
                settings(self.state)

    def test_rejects_production_domain(self):
        self.state["resources"][0]["instances"][0]["attributes"]["domain"] = "lab-audit-prod-abc"
        with self.assertRaises(ValueError):
            settings(self.state)
