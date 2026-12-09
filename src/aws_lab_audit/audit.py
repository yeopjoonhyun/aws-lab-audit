"""Collect and compare project-scoped reports."""

from datetime import datetime, timezone

from botocore.exceptions import BotoCoreError, ClientError


RESOURCE_LABELS = {
    "ebs": "EBS 볼륨", "eip": "Elastic IP", "nat": "NAT 게이트웨이", "snapshot": "EBS 스냅샷",
}
RESOURCE_STATES = {
    "review": "점검 대상",
    "retained": "유지 예외",
    "in_use": "연결됨",
    "unknown": "상태 확인 필요",
}
REPORT_VERSION = 3
# Older reports stay comparable with reports of the same version.
KINDS_BY_VERSION = {
    1: ("ebs", "eip"),
    2: ("ebs", "eip", "nat"),
    3: ("ebs", "eip", "nat", "snapshot"),
}
# Deleted and failed NAT gateways stay listed for a while but no longer bill.
NAT_BILLABLE_STATES = ["pending", "available", "deleting"]


def _tags(resource):
    return {tag["Key"]: tag.get("Value", "") for tag in resource.get("Tags", [])}


def _classify(kind, resource, tags):
    if kind == "ebs":
        resource_id = resource["VolumeId"]
        state = resource.get("State", "unknown")
        available = state == "available" and not resource.get("Attachments")
        connected = state == "in-use"
        evidence = f"State={state}, Size={resource.get('Size', '?')} GiB"
    elif kind == "nat":
        resource_id = resource["NatGatewayId"]
        state = resource.get("State", "unknown")
        # A NAT gateway bills hourly whether or not traffic flows through it.
        available = state == "available"
        connected = False
        evidence = f"State={state}, Type={resource.get('ConnectivityType', '?')}"
    elif kind == "snapshot":
        resource_id = resource["SnapshotId"]
        state = resource.get("State", "unknown")
        images = resource.get("UsedByImages", [])
        available = state == "completed" and not images
        connected = bool(images)
        evidence = f"State={state}, Size={resource.get('VolumeSize', '?')} GiB"
        if images:
            evidence += f", AMI={','.join(images)}"
    else:
        resource_id = resource["AllocationId"]
        connected = any(resource.get(key) for key in (
            "AssociationId", "NetworkInterfaceId", "InstanceId",
        ))
        available = not connected
        evidence = "연결 정보 있음" if connected else "연결 정보 없음"

    if tags.get("Keep", "").lower() == "true":
        status = "retained"
        evidence += " · Keep=true"
    elif available:
        status = "review"
    elif connected:
        status = "in_use"
    else:
        status = "unknown"
    return {"id": resource_id, "status": status, "evidence": evidence}


def _scan(kind, fetch, project):
    try:
        items = []
        for resource in fetch():
            tags = _tags(resource)
            # EC2 filter values can match wildcards. Enforce exact scope here.
            if tags.get("Project") == project:
                items.append(_classify(kind, resource, tags))
        return {"status": "ok", "resources": sorted(items, key=lambda row: row["id"])}
    except ClientError as exc:
        return {"status": "unknown", "error": exc.response["Error"]["Code"], "resources": []}
    except BotoCoreError as exc:
        return {"status": "unknown", "error": type(exc).__name__, "resources": []}


def scan(session, region, project):
    """Discover existing resources using describe operations and account identity."""
    account_id = session.client("sts", region_name=region).get_caller_identity()["Account"]
    ec2 = session.client("ec2", region_name=region)
    filters = [{"Name": "tag:Project", "Values": [project]}]

    def fetch_volumes():
        pages = ec2.get_paginator("describe_volumes").paginate(Filters=filters)
        for page in pages:
            yield from page["Volumes"]

    def fetch_addresses():
        return ec2.describe_addresses(Filters=filters)["Addresses"]

    def fetch_nat_gateways():
        # This API names the parameter Filter, unlike DescribeVolumes.
        nat_filter = [*filters, {"Name": "state", "Values": NAT_BILLABLE_STATES}]
        for page in ec2.get_paginator("describe_nat_gateways").paginate(Filter=nat_filter):
            yield from page["NatGateways"]

    def fetch_snapshots():
        # A snapshot backing one of our AMIs cannot be deleted before the AMI is deregistered.
        used_by = {}
        for page in ec2.get_paginator("describe_images").paginate(Owners=["self"]):
            for image in page["Images"]:
                for mapping in image.get("BlockDeviceMappings", []):
                    snapshot_id = mapping.get("Ebs", {}).get("SnapshotId")
                    if snapshot_id:
                        used_by.setdefault(snapshot_id, []).append(image["ImageId"])
        # Without OwnerIds the API also returns every public snapshot in the region.
        pages = ec2.get_paginator("describe_snapshots").paginate(OwnerIds=["self"], Filters=filters)
        for page in pages:
            for item in page["Snapshots"]:
                yield {**item, "UsedByImages": sorted(used_by.get(item["SnapshotId"], []))}

    return {
        "schema_version": REPORT_VERSION,
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": {"account_id": account_id, "region": region, "project": project},
        "scans": {
            "ebs": _scan("ebs", fetch_volumes, project),
            "eip": _scan("eip", fetch_addresses, project),
            "nat": _scan("nat", fetch_nat_gateways, project),
            "snapshot": _scan("snapshot", fetch_snapshots, project),
        },
    }


def validate_report(snapshot):
    """Reject incomplete and unsupported files instead of treating them as empty."""
    version = snapshot.get("schema_version") if isinstance(snapshot, dict) else None
    if type(version) is not int or version not in KINDS_BY_VERSION:
        raise ValueError("지원하지 않는 보고서 형식입니다.")
    kinds = KINDS_BY_VERSION[version]
    scope = snapshot.get("scope")
    scope_keys = ("account_id", "region", "project")
    if not isinstance(scope, dict) or not all(
        isinstance(scope.get(key), str) and scope[key].strip() for key in scope_keys
    ):
        raise ValueError("보고서에 계정, 리전, 프로젝트 태그가 필요합니다.")
    scans = snapshot.get("scans")
    if not isinstance(scans, dict) or scans.keys() != set(kinds):
        names = ", ".join(RESOURCE_LABELS[kind] for kind in kinds)
        raise ValueError(f"보고서에 {names} 점검 결과가 모두 필요합니다.")

    for kind, result in scans.items():
        if not isinstance(result, dict) or result.get("status") not in ("ok", "unknown"):
            raise ValueError(f"{kind} 점검 상태가 올바르지 않습니다.")
        rows = result.get("resources")
        if not isinstance(rows, list):
            raise ValueError(f"{kind} 리소스 목록이 올바르지 않습니다.")
        if result["status"] == "unknown" and (rows or not isinstance(result.get("error"), str)):
            raise ValueError(f"{kind} 조회 실패 내역이 올바르지 않습니다.")
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or not (
                isinstance(row.get("id"), str)
                and row["id"]
                and row.get("status") in tuple(RESOURCE_STATES)
                and isinstance(row.get("evidence"), str)
            ):
                raise ValueError(f"{kind} 리소스 내역이 올바르지 않습니다.")
            if row["id"] in seen:
                raise ValueError(f"{kind} 보고서에 중복 리소스 ID가 있습니다.")
            seen.add(row["id"])


def compare(before, after):
    for label, report in (("이전 보고서", before), ("이후 보고서", after)):
        try:
            validate_report(report)
        except ValueError as error:
            raise ValueError(f"{label} — {error}") from error
    if before["schema_version"] != after["schema_version"]:
        raise ValueError("형식이 다른 보고서는 비교할 수 없습니다. 같은 버전으로 다시 조회하세요.")
    if before["scope"] != after["scope"]:
        raise ValueError("같은 AWS 계정, 리전, Project 태그의 보고서만 비교할 수 있습니다.")

    changes = {}
    for kind in KINDS_BY_VERSION[before["schema_version"]]:
        old_scan = before["scans"][kind]
        new_scan = after["scans"][kind]
        if old_scan["status"] != "ok" or new_scan["status"] != "ok":
            changes[kind] = {
                "status": "unknown",
                "before": old_scan.get("error", "ok"),
                "after": new_scan.get("error", "ok"),
            }
            continue
        old = {row["id"]: row for row in old_scan["resources"]}
        new = {row["id"]: row for row in new_scan["resources"]}
        changes[kind] = {
            "status": "ok",
            "added": [new[key] for key in sorted(new.keys() - old.keys())],
            "no_longer_visible": [old[key] for key in sorted(old.keys() - new.keys())],
            "changed": [
                {"before": old[key], "after": new[key]}
                for key in sorted(old.keys() & new.keys()) if old[key] != new[key]
            ],
            "unchanged": [
                new[key] for key in sorted(old.keys() & new.keys()) if old[key] == new[key]
            ],
        }
    return changes
