"""Private Lambda entry point for a single deployment-defined audit scope."""

import json
import os
import time

import boto3
from botocore.exceptions import ClientError

from .audit import scan
from .history import expiration, save_report


def lambda_handler(event, context):
    """Require a stable run ID for persisted scans. Keep standalone scans read-only."""
    started = time.monotonic()
    record = {"run": None, "stage": "validate", "lookup_errors": {}}
    try:
        result = _execute(event, record)
        record["status"] = "completed"
        return result
    except Exception as error:
        record["status"] = "failed"
        record["error"] = (error.response["Error"]["Code"] if isinstance(error, ClientError)
                           else type(error).__name__)
        raise
    finally:
        record["duration_ms"] = round((time.monotonic() - started) * 1000)
        print(json.dumps(record))


def _execute(event, record):
    table = os.getenv("AUDIT_TABLE")
    if table is not None:
        if not table.strip():
            raise RuntimeError("AUDIT_TABLE 설정이 비어 있습니다.")
        if not isinstance(event, dict) or event.keys() != {"run"}:
            raise ValueError("저장 요청에는 실행 ID만 필요합니다.")
        expiration(event["run"])
        record["run"] = event["run"]
    elif event != {}:
        raise ValueError("점검 요청은 빈 JSON 객체여야 합니다.")
    region = os.getenv("AUDIT_REGION", "")
    project = os.getenv("AUDIT_PROJECT", "")
    if not region.strip() or not project.strip():
        raise RuntimeError("AUDIT_REGION과 AUDIT_PROJECT 설정이 필요합니다.")
    record["stage"] = "scan"
    session = boto3.Session()
    report = scan(session, region, project)
    record["lookup_errors"] = {
        kind: result["error"] for kind, result in report["scans"].items()
        if result["status"] == "unknown"
    }
    if table is None:
        return report
    record["stage"] = "save"
    return save_report(session.client("dynamodb", region_name=region), table, event["run"], report)
