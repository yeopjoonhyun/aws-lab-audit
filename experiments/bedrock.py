"""Compare rule summaries with optional, explicitly enabled Nova Micro calls."""

import argparse
import json
from collections import Counter
from pathlib import Path

import boto3
from botocore.config import Config

from aws_lab_audit.audit import RESOURCE_LABELS, RESOURCE_STATES, validate_report

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
MODEL = "amazon.nova-micro-v1:0"
REGION = "ap-southeast-2"


def explain(report):
    validate_report(report)
    if report["scope"] != {"account_id": "000000000000", "region": REGION, "project": "demo"}:
        raise ValueError("가상 예제만 허용합니다.")
    lines = []
    for kind, result in report["scans"].items():
        if result["status"] == "unknown":
            summary = "조회 실패, 수량 미확인"
        else:
            counts = Counter(row["status"] for row in result["resources"])
            summary = ", ".join(f"{RESOURCE_STATES[key]} {n}건" for key, n in sorted(counts.items()))
        lines.append(f"{RESOURCE_LABELS[kind]} {summary or '0건'}")
    return "\n".join(lines)


def compare_case(case, client=None):
    rules = explain(json.loads((EXAMPLES / f"{case}.json").read_text(encoding="utf-8")))
    result = {"case": case, "rules": rules}
    if client is not None:
        prompt = (
            "AWS 실습 운영자에게 아래 점검 결과를 한국어 두 문장으로 요약하세요. "
            "점검 대상의 종류와 합계, 조회 실패, 유지 예외와 연결 상태를 구분하세요. "
            "삭제를 권고하거나 비용을 추측하지 마세요.\n" + rules
        )
        response = client.converse(
            modelId=MODEL,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"temperature": 0, "maxTokens": 256},
        )
        result.update(answer=response["output"]["message"]["content"][0]["text"],
                      usage=response["usage"], stop=response["stopReason"],
                      latency_ms=response["metrics"]["latencyMs"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Bedrock 유료 호출 3회")
    client = None
    if parser.parse_args().live:
        client = boto3.client("bedrock-runtime", region_name=REGION,
                              config=Config(retries={"total_max_attempts": 1}))
    for case in ("before", "after", "partial"):
        print(json.dumps(compare_case(case, client), ensure_ascii=False), flush=True)
