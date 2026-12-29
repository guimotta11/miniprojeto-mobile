"""Run a small AWS integration test and capture account-free CloudWatch evidence."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

from aws_session import lab_session, stack_outputs


def require(condition, label):
    if not condition:
        raise RuntimeError(f"FAILED: {label}")


def api_call(url, token=None):
    headers = {"Authorization": "Bearer " + token} if token else {}
    started = time.perf_counter()
    try:
        with urlopen(Request(url, headers=headers), timeout=25) as response:
            status, response_headers, body = response.status, response.headers, response.read()
    except HTTPError as error:
        status, response_headers, body = error.code, error.headers, error.read()
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    request_id = response_headers.get("apigw-requestid") or response_headers.get("x-amzn-requestid")
    time.sleep(1)
    return status, json.loads(body), request_id, elapsed


def log_records(logs, group, start_ms):
    for page in logs.get_paginator("filter_log_events").paginate(logGroupName=group, startTime=start_ms):
        for event in page["events"]:
            message = event["message"]
            if "{" in message:
                try:
                    yield json.loads(message[message.index("{"):])
                except ValueError:
                    continue


def metric(cloudwatch, namespace, name, dimensions, start, end, statistic="Sum"):
    datapoints = cloudwatch.get_metric_statistics(
        Namespace=namespace, MetricName=name, Dimensions=dimensions,
        StartTime=start, EndTime=end, Period=60, Statistics=[statistic, "SampleCount"]
        if statistic == "Average" else [statistic],
    )["Datapoints"]
    if not datapoints:
        return None
    if statistic == "Average":
        return round(sum(p["Average"] * p["SampleCount"] for p in datapoints)
                     / sum(p["SampleCount"] for p in datapoints), 2)
    return int(sum(p[statistic] for p in datapoints))


def telemetry(session, stack_name, outputs, start, expected_api, expected_lambda):
    logs = session.client("logs")
    cw = session.client("cloudwatch")
    dimensions = [{"Name": "Lab", "Value": stack_name}]
    metric_start = start.replace(second=0, microsecond=0)
    start_ms = int(start.timestamp() * 1000)
    deadline = time.monotonic() + 360
    while True:
        end = datetime.now(timezone.utc) + timedelta(minutes=1)
        api_ids = {r.get("requestId") for r in log_records(logs, outputs["ApiLogGroup"], start_ms)}
        records = {r.get("requestId"): r for r in log_records(logs, outputs["FunctionLogGroup"], start_ms)
                   if r.get("event") == "cep_lookup"}
        matched = expected_lambda & api_ids & records.keys()
        custom = {name: metric(cw, "CepLookupLab", name, dimensions, metric_start, end)
                  for name in ("CacheHit", "CacheMiss", "UpstreamCall", "UpstreamFailure", "CacheFailure")}
        custom["CacheHitLatencyMs"] = metric(cw, "CepLookupLab", "CacheHitLatency", dimensions, metric_start, end, "Average")
        custom["CacheMissLatencyMs"] = metric(cw, "CepLookupLab", "CacheMissLatency", dimensions, metric_start, end, "Average")
        lambda_dimension = [{"Name": "FunctionName", "Value": outputs["FunctionName"]}]
        api_dimension = [{"Name": "ApiId", "Value": outputs["ApiId"]}]
        standard = {
            "api_requests": metric(cw, "AWS/ApiGateway", "Count", api_dimension, metric_start, end),
            "api_4xx": metric(cw, "AWS/ApiGateway", "4xx", api_dimension, metric_start, end),
            "api_5xx": metric(cw, "AWS/ApiGateway", "5xx", api_dimension, metric_start, end),
            "lambda_invocations": metric(cw, "AWS/Lambda", "Invocations", lambda_dimension, metric_start, end),
            "lambda_errors": metric(cw, "AWS/Lambda", "Errors", lambda_dimension, metric_start, end),
        }
        result = {"expected_api_requests": len(expected_api), "matched_api_request_ids": len(expected_api & api_ids),
                  "expected_lambda_requests": len(expected_lambda), "matched_lambda_request_ids": len(matched),
                  "outcomes": {outcome: sum(records[r]["outcome"] == outcome for r in matched)
                               for outcome in ("hit", "miss", "not_found", "invalid", "forbidden", "upstream_error")},
                  "custom_metrics": custom, "standard_metrics": standard}
        ready = (
            expected_api <= api_ids and matched == expected_lambda
            and (standard["api_requests"] or 0) >= len(expected_api)
            and (standard["lambda_invocations"] or 0) >= len(expected_lambda)
            and custom["CacheHit"] is not None and custom["CacheHit"] >= 2
            and custom["UpstreamCall"] is not None and custom["UpstreamCall"] >= 3
            and custom["CacheHitLatencyMs"] is not None and custom["CacheMissLatencyMs"] is not None
        )
        if ready or time.monotonic() >= deadline:
            return result
        time.sleep(15)


def run(session, stack_name, outputs, region):
    start = datetime.now(timezone.utc)
    checks, expected_api, expected_lambda = [], set(), set()
    auth = session.client("cognito-idp")
    dynamodb = session.client("dynamodb")
    table = session.resource("dynamodb").Table(outputs["TableName"])
    username = "lab-" + uuid.uuid4().hex[:12]
    pool = outputs["UserPoolId"]
    created = False
    cep = "01001000"
    require("Item" not in table.get_item(Key={"cep": cep}, ConsistentRead=True),
            "Use a dedicated test stack with an empty cache for 01001000")

    def check(label, condition, detail=None):
        require(condition, label)
        checks.append({"check": label, "result": "passed", "detail": detail})
        print("PASS", label, flush=True)

    def request(label, path, token, expected_status, invokes=True, validate=lambda p: True):
        status, payload, request_id, elapsed = api_call(outputs["ApiUrl"] + "/cep/" + path, token)
        require(request_id, "API Gateway request ID")
        expected_api.add(request_id)
        if invokes:
            expected_lambda.add(request_id)
        check(label, status == expected_status and validate(payload),
              {"http_status": status, "client_latency_ms": elapsed, "source": payload.get("source")})
        return payload

    try:
        configuration = dynamodb.describe_time_to_live(TableName=outputs["TableName"])["TimeToLiveDescription"]
        check("DynamoDB TTL configured", configuration.get("AttributeName") == "expiresAt"
              and configuration["TimeToLiveStatus"] in ("ENABLED", "ENABLING"), configuration["TimeToLiveStatus"])
        request("Missing token rejected", cep, None, 401, False)
        request("Invalid token rejected", cep, "invalid", 401, False)
        auth.admin_create_user(UserPoolId=pool, Username=username, MessageAction="SUPPRESS")
        created = True
        password = "Aa1!" + secrets.token_urlsafe(24)
        auth.admin_set_user_password(UserPoolId=pool, Username=username, Password=password, Permanent=True)
        tokens = auth.initiate_auth(ClientId=outputs["ClientId"], AuthFlow="USER_PASSWORD_AUTH",
                                    AuthParameters={"USERNAME": username, "PASSWORD": password})["AuthenticationResult"]
        check("Cognito test user authenticated", bool(tokens.get("AccessToken")))
        request("ID token rejected", cep, tokens["IdToken"], 403)
        token = tokens["AccessToken"]
        first = request("Cold cache resolves a real ViaCEP address", cep, token, 200,
                        validate=lambda p: p.get("source") == "viacep" and p.get("cep") == "01001-000"
                        and p.get("uf") == "SP")
        hit = request("Formatted CEP uses the existing cache", "01001-000", token, 200,
                      validate=lambda p: p["source"] == "cache" and p["cep"] == first["cep"]
                      and p["cacheExpiresAt"] == first["cacheExpiresAt"])
        request("Repeated raw CEP uses the same cache", cep, token, 200,
                validate=lambda p: p["source"] == "cache" and p["localidade"] == hit["localidade"])
        row = table.get_item(Key={"cep": cep}, ConsistentRead=True)["Item"]
        check("Persisted cache and future expiration", row["expiresAt"] == first["cacheExpiresAt"]
              and row["expiresAt"] > int(time.time()) and row["address"]["uf"] == "SP")
        request("Invalid CEP rejected before upstream", "1234567", token, 400)
        request("Nonexistent valid-format CEP returns 404", "99999999", token, 404)
        table.update_item(Key={"cep": cep}, UpdateExpression="SET expiresAt = :expired",
                          ConditionExpression="attribute_exists(cep)",
                          ExpressionAttributeValues={":expired": int(time.time()) - 1})
        request("Expired cache refreshes from ViaCEP", "01001-000", token, 200,
                validate=lambda p: p["source"] == "viacep" and p["cacheExpiresAt"] > int(time.time()))
    finally:
        try:
            table.delete_item(Key={"cep": cep})
        finally:
            if created:
                auth.admin_delete_user(UserPoolId=pool, Username=username)
    check("Temporary user and cache entry removed", created)
    print("Waiting for CloudWatch logs and metrics…", flush=True)
    evidence = telemetry(session, stack_name, outputs, start, expected_api, expected_lambda)
    return {"date_utc": start.isoformat(), "region": region, "checks": checks, "cloudwatch": evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stack-name", required=True)
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--profile")
    parser.add_argument("--output", default="test-evidence.json")
    args = parser.parse_args()
    session = lab_session(args.region, args.profile)
    evidence = run(session, args.stack_name, stack_outputs(session, args.stack_name), args.region)
    Path(args.output).write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    cw = evidence["cloudwatch"]
    require(cw["matched_api_request_ids"] == cw["expected_api_requests"]
            and cw["matched_lambda_request_ids"] == cw["expected_lambda_requests"], "CloudWatch request correlation")
    custom = cw["custom_metrics"]
    require(cw["outcomes"]["hit"] == 2 and cw["outcomes"]["miss"] == 2
            and cw["outcomes"]["not_found"] == 1 and (custom["CacheHit"] or 0) >= 2
            and (custom["UpstreamCall"] or 0) >= 3 and custom["UpstreamFailure"] == 0
            and custom["CacheFailure"] == 0 and custom["CacheHitLatencyMs"] is not None
            and custom["CacheMissLatencyMs"] is not None,
            "CloudWatch cache outcomes and metrics")
    require((cw["standard_metrics"]["api_requests"] or 0) >= cw["expected_api_requests"]
            and (cw["standard_metrics"]["lambda_invocations"] or 0) >= cw["expected_lambda_requests"],
            "CloudWatch request and invocation metrics")
    require(cw["standard_metrics"]["api_5xx"] == 0 and cw["standard_metrics"]["lambda_errors"] == 0,
            "Zero API 5xx and Lambda errors")


if __name__ == "__main__":
    main()
