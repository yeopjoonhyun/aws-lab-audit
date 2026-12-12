"""Private Lambda entry point for a single deployment-defined audit scope."""

import os

import boto3

from .audit import scan


def lambda_handler(event, context):
    """Accept an empty invocation and return the CLI-compatible snapshot."""
    if event != {}:
        raise ValueError("점검 요청은 빈 JSON 객체여야 합니다.")
    region = os.getenv("AUDIT_REGION", "")
    project = os.getenv("AUDIT_PROJECT", "")
    if not region.strip() or not project.strip():
        raise RuntimeError("AUDIT_REGION과 AUDIT_PROJECT 설정이 필요합니다.")
    return scan(boto3.Session(), region, project)
