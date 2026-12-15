"""Private Lambda entry point for a single deployment-defined audit scope."""

import os

import boto3

from .audit import scan
from .history import expiration, save_report


def lambda_handler(event, context):
    """Require a stable run ID for persisted scans. Keep standalone scans read-only."""
    table = os.getenv("AUDIT_TABLE")
    if table is not None:
        if not table.strip():
            raise RuntimeError("AUDIT_TABLE 설정이 비어 있습니다.")
        if not isinstance(event, dict) or event.keys() != {"run"}:
            raise ValueError("저장 요청에는 실행 ID만 필요합니다.")
        expiration(event["run"])
    elif event != {}:
        raise ValueError("점검 요청은 빈 JSON 객체여야 합니다.")
    region = os.getenv("AUDIT_REGION", "")
    project = os.getenv("AUDIT_PROJECT", "")
    if not region.strip() or not project.strip():
        raise RuntimeError("AUDIT_REGION과 AUDIT_PROJECT 설정이 필요합니다.")
    session = boto3.Session()
    report = scan(session, region, project)
    if table is None:
        return report
    return save_report(session.client("dynamodb", region_name=region), table, event["run"], report)
