"""Scoped DynamoDB history for audit snapshots."""

import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from .audit import compare, validate_report


def new_run():
    """Create once before dispatch. Reuse the entire string on retry."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ") + "#" + str(uuid4())


def expiration(run):
    if not isinstance(run, str):
        raise ValueError("Invalid run ID")
    stamp, token = run.split("#")
    started = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if (stamp != started.strftime("%Y-%m-%dT%H:%M:%S.%fZ") or str(UUID(token)) != token
            or started > now + timedelta(minutes=5) or started <= now - timedelta(days=30)):
        raise ValueError("Invalid or expired run ID")
    return int((started + timedelta(days=30)).timestamp())


def _scope(scope):
    return {"S": "#".join(scope[key] for key in ("account_id", "region", "project"))}


def _read(item, scope, run):
    if item["scope"] != _scope(scope) or item["run"] != {"S": run}:
        raise ValueError("Unexpected history key")
    report = json.loads(item["report"]["S"])
    validate_report(report)
    if report["scope"] != scope:
        raise ValueError("Unexpected report scope")
    return report


def save_report(client, table, run, report):
    """First writer wins, including concurrent retries with different scan results."""
    validate_report(report)
    scope = report["scope"]
    item = {
        "scope": _scope(scope),
        "run": {"S": run},
        "report": {"S": json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":"))},
        "expires_at": {"N": str(expiration(run))},
    }
    size = sum(len(key.encode()) + len(next(iter(value.values())).encode()) for key, value in item.items())
    if size > 350 * 1024:
        raise ValueError("History item exceeds 350 KiB")
    try:
        client.put_item(
            TableName=table, Item=item, ConditionExpression="attribute_not_exists(#run)",
            ExpressionAttributeNames={"#run": "run"}, ReturnValuesOnConditionCheckFailure="ALL_OLD",
        )
    except client.exceptions.ConditionalCheckFailedException as error:
        if "Item" not in error.response:
            raise
        return _read(error.response["Item"], scope, run)
    return report


def get_report(client, table, scope, run):
    item = client.get_item(
        TableName=table, Key={"scope": _scope(scope), "run": {"S": run}}, ConsistentRead=True,
    ).get("Item")
    if not item or int(item["expires_at"]["N"]) <= datetime.now(timezone.utc).timestamp():
        return None
    return _read(item, scope, run)


def compare_runs(client, table, scope, before_run, after_run):
    """Compare two saved snapshots within one server-selected scope, in caller order."""
    if before_run == after_run:
        raise ValueError("Select two distinct runs")
    reports = []
    for run in (before_run, after_run):
        report = get_report(client, table, scope, run)
        if report is None:
            raise LookupError("Run unavailable in this scope")
        reports.append(report)
    before, after = reports
    return {
        "report_schema_version": before["schema_version"],
        "scope": before["scope"],
        "changes": compare(before, after),
    }


def recent_runs(client, table, scope, limit=20):
    """List unexpired run IDs, newest first, without transferring report bodies."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    query = {
        "TableName": table,
        "KeyConditionExpression": "#scope = :scope",
        "FilterExpression": "expires_at > :now",
        "ExpressionAttributeNames": {"#scope": "scope", "#run": "run"},
        "ExpressionAttributeValues": {
            ":scope": _scope(scope), ":now": {"N": str(int(datetime.now(timezone.utc).timestamp()))},
        },
        "ProjectionExpression": "#run",
        "ScanIndexForward": False,
        "ConsistentRead": True,
    }
    runs = []
    while len(runs) < limit:
        page = client.query(**query, Limit=limit - len(runs))
        runs.extend(item["run"]["S"] for item in page["Items"])
        if not page.get("LastEvaluatedKey"):
            break
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return runs
