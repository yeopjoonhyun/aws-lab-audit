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
    tf("plan", "-input=false", "-refresh=false", "-var=project=demo", "-out=check.tfplan")
    plan = json.loads(tf("show", "-json", "check.tfplan"))
    state = json.loads((root / ".terraform/terraform.tfstate").read_text())
    assert state["backend"]["config"]["path"] == f"{stage}.tfstate"
    prefix = f"aws-lab-audit-{stage}"
    names = {
        "aws_lambda_function": ("function_name", prefix),
        "aws_dynamodb_table": ("name", prefix + "-history"),
        "aws_cloudwatch_log_group": ("name", "/aws/lambda/" + prefix),
        "aws_iam_role": ("name", prefix + "-scan"),
        "aws_iam_role_policy": ("name", prefix + "-access"),
    }
    for resource in plan["resource_changes"]:
        if resource["mode"] != "managed":
            continue
        field, expected = names.pop(resource["type"])
        change = resource["change"]
        assert change["actions"] == ["create"]
        assert change["after"][field] == expected
        if resource["type"] == "aws_lambda_function":
            assert change["after"]["environment"][0]["variables"]["AUDIT_TABLE"] == prefix + "-history"
    assert not names, names
    with zipfile.ZipFile(root / f"{prefix}.zip") as package:
        for filename in ("__init__.py", "audit.py", "handler.py", "history.py"):
            path = "aws_lab_audit/" + filename
            assert package.read(path) == (workspace / "src" / path).read_bytes()
    print(f"{stage}: separate state, 5 expected creates, own table, ZIP contents verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        workspace = Path(directory)
        shutil.copytree(INFRA / "modules", workspace / "infra/modules")
        (workspace / "src").symlink_to(INFRA.parent / "src")
        for stage in ("dev", "prod"):
            check(stage, workspace)
