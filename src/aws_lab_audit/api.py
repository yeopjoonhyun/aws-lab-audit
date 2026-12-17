"""HTTP API v2 adapter. Only API Gateway may supply the JWT context."""
import json
import os
import re
from urllib.parse import unquote

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from .history import compare_runs, get_report, new_run, recent_runs

ROUTES = {"GET /runs", "GET /runs/{run}", "POST /comparisons", "POST /scans"}


def response(status, body):
    return {"statusCode": status, "headers": {"Content-Type": "application/json",
                                             "Cache-Control": "no-store"},
            "body": json.dumps(body, ensure_ascii=False)}


def operator(groups):
    # HTTP API can serialize Cognito's group array as a bracketed string.
    if isinstance(groups, list):
        return "operators" in groups
    if not isinstance(groups, str):
        return False
    return "operators" in re.split(r"[,\s]+", groups.strip("[]"))


def lambda_handler(event, context):
    route = event.get("routeKey")
    if route not in ROUTES:
        return response(404, {"error": "NOT_FOUND"})
    jwt = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {})
    claims = jwt.get("claims", {})
    if claims.get("token_use") != "access":
        return response(401, {"error": "UNAUTHENTICATED"})
    scan = route == "POST /scans"
    required = "audit/scan" if scan else "audit/read"
    if required not in (jwt.get("scopes") or []) or (scan and not operator(claims.get("cognito:groups"))):
        return response(403, {"error": "FORBIDDEN"})

    try:
        if event.get("rawQueryString") or event.get("queryStringParameters") or event.get("isBase64Encoded"):
            raise ValueError
        body = json.loads(event.get("body") or "{}")
        if route == "POST /comparisons":
            if not isinstance(body, dict) or body.keys() != {"before", "after"}:
                raise ValueError
            before, after = body["before"], body["after"]
            if before == after or not all(isinstance(v, str) and 0 < len(v.encode()) <= 1024
                                          for v in (before, after)):
                raise ValueError
        elif body != {}:
            raise ValueError
        if route == "GET /runs/{run}":
            run = unquote(event["pathParameters"]["run"])
            if not 0 < len(run.encode()) <= 1024:
                raise ValueError
    except (ValueError, KeyError, TypeError):
        return response(400, {"error": "INVALID_REQUEST"})

    region = os.environ["AUDIT_REGION"]
    try:
        if scan:
            result = boto3.client("lambda", region_name=region).invoke(
                FunctionName=os.environ["SCAN_FUNCTION"],
                Payload=json.dumps({"run": new_run()}).encode(),
            )
            if result.get("FunctionError"):
                return response(502, {"error": "SCAN_FAILED"})
            return response(200, json.load(result["Payload"]))

        scope = {"account_id": context.invoked_function_arn.split(":")[4],
                 "region": region, "project": os.environ["AUDIT_PROJECT"]}
        args = (boto3.client("dynamodb", region_name=region), os.environ["AUDIT_TABLE"], scope)
        if route == "GET /runs":
            return response(200, {"runs": recent_runs(*args)})
        if route == "GET /runs/{run}":
            report = get_report(*args, run)
            if report is None:
                return response(404, {"error": "NOT_FOUND"})
            return response(200, report)
        return response(200, compare_runs(*args, before, after))
    except LookupError:
        return response(404, {"error": "NOT_FOUND"})
    except ValueError:
        return response(409, {"error": "INCOMPATIBLE_REPORT"})
    except (BotoCoreError, ClientError):
        return response(502, {"error": "AWS_REQUEST_FAILED"})
