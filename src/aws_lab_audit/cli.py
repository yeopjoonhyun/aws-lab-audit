"""Command-line interface for read-only AWS lab audits."""

import argparse
import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from .audit import RESOURCE_LABELS, RESOURCE_STATES, compare, scan


def _read(path):
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"{path}의 JSON이 올바르지 않습니다 (줄 {error.lineno}, 열 {error.colno})."
        ) from error
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}의 내용을 UTF-8로 읽을 수 없습니다.") from error


def _write_report(path, snapshot):
    stream = path.open("x", encoding="utf-8")
    try:
        with stream:
            json.dump(snapshot, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except BaseException:
        # Remove this run's incomplete output on write, close, or interrupt errors.
        path.unlink(missing_ok=True)
        raise


def _scope(snapshot):
    scope = snapshot["scope"]
    return f"{scope['region']} | Project={scope['project']}"


def _row(resource):
    state = RESOURCE_STATES[resource["status"]]
    return f"{resource['id']}  {state}  ({resource['evidence']})"


def _show_snapshot(snapshot):
    print(f"AWS 점검 · {_scope(snapshot)} · {snapshot['scanned_at']}")
    for kind, result in snapshot["scans"].items():
        print(f"\n{RESOURCE_LABELS[kind]}")
        if result["status"] == "unknown":
            print(f"  확인 불가 ({result['error']})")
        elif not result["resources"]:
            print("  해당 Project 태그의 리소스 없음")
        else:
            for resource in result["resources"]:
                print(f"  {_row(resource)}")


def _show_comparison(before, comparison):
    print(f"AWS 정리 전후 비교 · {_scope(before)}")
    labels = {
        "added": "새로 조회됨",
        "no_longer_visible": "이 태그 범위에서 더 이상 조회되지 않음",
        "unchanged": "변경 없음",
    }
    for kind, result in comparison.items():
        print(f"\n{RESOURCE_LABELS[kind]}")
        if result["status"] == "unknown":
            print(f"  비교 불가 (이전: {result['before']}, 이후: {result['after']})")
            continue
        if not any(result[key] for key in (*labels, "changed")):
            print("  두 보고서 모두 리소스 없음")
        for key, label in labels.items():
            for resource in result[key]:
                print(f"  {label}: {_row(resource)}")
        for change in result["changed"]:
            print(f"  변경 전: {_row(change['before'])}")
            print(f"  변경 후: {_row(change['after'])}")


def _argument_parser():
    parser = argparse.ArgumentParser(description="AWS 실습 환경의 잔여 리소스 점검")
    commands = parser.add_subparsers(dest="command", required=True)

    scan_parser = commands.add_parser(
        "scan",
        help="EBS 볼륨, Elastic IP, NAT 게이트웨이, EBS 스냅샷을 조회해 JSON으로 저장",
    )
    scan_parser.add_argument("--region", required=True, help="AWS 리전")
    scan_parser.add_argument("--project", required=True, help="Project 태그의 정확한 값")
    scan_parser.add_argument("--profile", help="AWS 공유 설정 파일에 정의된 프로필")
    scan_parser.add_argument("--output", required=True, type=Path, help="보고서 파일 경로")
    scan_parser.add_argument(
        "--fail-on-review", action="store_true",
        help="조회 완료 후 점검 대상이 남아 있으면 종료 코드 3 반환",
    )

    compare_parser = commands.add_parser("compare", help="같은 범위의 보고서 두 개 비교")
    compare_parser.add_argument("before", type=Path, help="이전 JSON 보고서")
    compare_parser.add_argument("after", type=Path, help="이후 JSON 보고서")
    compare_parser.add_argument(
        "--json", dest="json_output", action="store_true",
        help="비교 결과를 표준 출력에 JSON으로 표시",
    )
    compare_parser.add_argument(
        "--fail-on-review", action="store_true",
        help="비교 완료 후 이후 보고서에 점검 대상이 있으면 종료 코드 3 반환",
    )
    return parser


def main(argv=None):
    args = _argument_parser().parse_args(argv)
    try:
        if args.command == "scan":
            if not args.region.strip() or not args.project.strip():
                raise ValueError("리전과 프로젝트 태그는 비어 있을 수 없습니다.")
            snapshot = scan(boto3.Session(profile_name=args.profile), args.region, args.project)
            _write_report(args.output, snapshot)
            _show_snapshot(snapshot)
            print(f"\n보고서: {args.output}")
            results = snapshot["scans"]
        else:
            before, snapshot = _read(args.before), _read(args.after)
            results = compare(before, snapshot)
            if args.json_output:
                report = {
                    "report_schema_version": before["schema_version"],
                    "scope": before["scope"],
                    "changes": results,
                }
                print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
            else:
                _show_comparison(before, results)
        if any(result["status"] == "unknown" for result in results.values()):
            return 2
        if args.fail_on_review and any(
            resource["status"] == "review"
            for result in snapshot["scans"].values()
            for resource in result["resources"]
        ):
            return 3
        return 0
    except ClientError as exc:
        print(f"AWS 요청 실패: {exc.response['Error']['Code']}", file=sys.stderr)
    except (OSError, ValueError, BotoCoreError) as exc:
        print(f"실행 실패: {exc}", file=sys.stderr)
    return 1
