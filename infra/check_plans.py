"""Inspect isolated, empty-state plans. No AWS credentials or apply required."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

INFRA = Path(__file__).resolve().parent
OFFLINE = """
provider "aws" {
  access_key = "offline"
  secret_key = "offline"
  skip_credentials_validation = true
  skip_requesting_account_id = true
  skip_metadata_api_check = true
  skip_region_validation = true
  allowed_account_ids = null
}
"""


def check(stage, workspace):
    root = workspace / "infra" / stage
    source = INFRA / stage
    root.mkdir()
    for path in [*source.glob("*.tf"), source / ".terraform.lock.hcl"]:
        shutil.copy(path, root)
    (root / "offline_override.tf").write_text(OFFLINE)
    env = {k: os.environ[k] for k in ("HOME", "PATH")}
    env["CHECKPOINT_DISABLE"] = "1"

    def tf(*args):
        return subprocess.check_output(["terraform", *args], cwd=root, env=env, text=True)

    tf("init", "-input=false", "-lockfile=readonly", f"-plugin-dir={source}/.terraform/providers")
    tf("validate")
    extra = ["account_id=000000000000"] if stage == "dev" else ["origin=https://demo.example.org", "alert_email=ops@example.org"]
    tf("plan", *("-var=" + v for v in extra), "-input=false", "-refresh=false", "-var=project=demo", "-out=check.tfplan")
    plan = json.loads(tf("show", "-json", "check.tfplan"))
    state = json.loads((root / ".terraform/terraform.tfstate").read_text())
    assert state["backend"]["config"]["path"] == f"{stage}.tfstate"
    prefix = f"aws-lab-audit-{stage}"
    managed = {}
    for resource in plan["resource_changes"]:
        if resource["mode"] == "managed":
            change = resource["change"]
            assert change["actions"] == ["create"]
            managed[resource["address"]] = change["after"]
    expected = 30 if stage == "dev" else 32
    assert len(managed) == expected
    opposite = "prod" if stage == "dev" else "dev"
    assert "aws-lab-audit-" + opposite not in json.dumps(managed)
    assert ("aws_iam_role.deploy" in managed) == (stage == "dev")
    table = managed["module.audit.aws_dynamodb_table.history"]
    assert table["name"] == prefix + "-history"
    assert table["deletion_protection_enabled"] == (stage == "prod")
    assert table["point_in_time_recovery"][0]["enabled"] == (stage == "prod")
    alarm = managed["module.audit.aws_cloudwatch_metric_alarm.scan"]
    assert alarm["dimensions"] == {"FunctionName": prefix}
    assert alarm["metric_name"] == "Errors" and alarm["threshold"] == 1
    assert managed["module.audit.aws_sqs_queue.alerts"]["name"] == prefix + "-alerts"
    email = managed.get("module.audit.aws_sns_topic_subscription.email[0]")
    if stage == "prod":
        assert email["protocol"] == "email" and email["endpoint"] == "ops@example.org"
        assert "module.audit.aws_cloudwatch_event_target.email[0]" in managed
    else:
        assert email is None and not any("aws_sns_" in address for address in managed)
    pool = managed["module.audit.aws_cognito_user_pool.audit"]
    assert pool["mfa_configuration"] == "ON"
    assert pool["software_token_mfa_configuration"] == [{"enabled": True}]
    for unit, suffix in (("scan", ""), ("api", "-api")):
        fn = managed["module.audit.aws_lambda_function." + unit]
        assert fn["function_name"] == prefix + suffix
        assert fn["environment"][0]["variables"]["AUDIT_TABLE"] == prefix + "-history"
        assert managed["module.audit.aws_iam_role." + unit]["name"] == prefix + "-" + unit
        assert managed["module.audit.aws_cloudwatch_log_group." + unit]["name"] == "/aws/lambda/" + prefix + suffix
    for route in ("GET /runs", "GET /runs/{run}", "POST /scans", "POST /comparisons"):
        config = managed[f'module.audit.aws_apigatewayv2_route.audit["{route}"]']
        assert config["authorization_type"] == "JWT"
        assert config["authorization_scopes"] == ["audit/scan" if route == "POST /scans" else "audit/read"]
    with zipfile.ZipFile(root / f"{prefix}.zip") as package:
        for filename in ("__init__.py", "audit.py", "handler.py", "history.py", "api.py"):
            path = "aws_lab_audit/" + filename
            assert package.read(path) == (workspace / "src" / path).read_bytes()
    print(f"{stage}: separate state, {expected} expected creates, own table, ZIP contents verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        workspace = Path(directory)
        shutil.copytree(INFRA / "modules", workspace / "infra/modules")
        (workspace / "src").symlink_to(INFRA.parent / "src")
        for stage in ("dev", "prod"):
            check(stage, workspace)
