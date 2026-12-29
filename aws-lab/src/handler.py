"""Authenticated ViaCEP lookup with cache-aside and bounded upstream requests."""

import json
import os
import re
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from botocore.exceptions import BotoCoreError, ClientError
import boto3

CEP_PATTERN = re.compile(r"[0-9]{5}-?[0-9]{3}")
FIELDS = ("logradouro", "complemento", "bairro", "localidade", "uf", "ibge", "gia", "unidade")
UPSTREAM_TIMEOUT = 5
MAX_RESPONSE_BYTES = 32_768


class CepNotFound(Exception):
    pass


class UpstreamUnavailable(Exception):
    pass


def normalize_cep(value):
    if not isinstance(value, str) or CEP_PATTERN.fullmatch(value) is None:
        raise ValueError("CEP must contain eight digits")
    return value.replace("-", "")


def lookup_viacep(cep):
    request = Request(
        f"https://viacep.com.br/ws/{cep}/json/",
        headers={"Accept": "application/json", "User-Agent": "CEP-Lookup-Educational-Lab/1.0"},
    )
    try:
        with urlopen(request, timeout=UPSTREAM_TIMEOUT) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise UpstreamUnavailable("Unexpected provider response")
        data = json.loads(raw)
    except (HTTPError, URLError, TimeoutError, socket.timeout, ValueError) as error:
        raise UpstreamUnavailable("Provider unavailable") from error
    if not isinstance(data, dict):
        raise UpstreamUnavailable("Unexpected provider response")
    if data.get("erro") is True or data.get("erro") == "true":
        raise CepNotFound
    try:
        correct_cep = normalize_cep(data.get("cep")) == cep
    except ValueError:
        correct_cep = False
    if not correct_cep or not isinstance(data.get("localidade"), str) or not data["localidade"] or not data.get("uf"):
        raise UpstreamUnavailable("Unexpected provider response")
    if any(field in data and not isinstance(data[field], str) for field in FIELDS):
        raise UpstreamUnavailable("Unexpected provider response")
    return {field: data.get(field, "") for field in FIELDS}


def respond(status, data):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8", "cache-control": "no-store"},
        "body": json.dumps(data, ensure_ascii=False),
    }


def address_response(cep, address, expires_at, source):
    return respond(200, {
        "cep": f"{cep[:5]}-{cep[5:]}",
        **address,
        "source": source,
        "cacheExpiresAt": int(expires_at) if expires_at is not None else None,
    })


def handle(event, table, ttl_seconds, provider=lookup_viacep, clock=time.time):
    """Return (HTTP response, result label) without recording credentials or addresses."""
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    if not claims.get("sub") or claims.get("token_use") != "access":
        return respond(403, {"error": "Access token required"}), "forbidden"
    try:
        cep = normalize_cep((event.get("pathParameters") or {}).get("cep"))
    except ValueError:
        return respond(400, {"error": "CEP must contain eight digits"}), "invalid"

    try:
        item = table.get_item(Key={"cep": cep}, ConsistentRead=True).get("Item")
    except (BotoCoreError, ClientError):
        return respond(503, {"error": "Cache unavailable; please retry later"}), "cache_error"
    if item and item["expiresAt"] > int(clock()):
        return address_response(cep, item["address"], item["expiresAt"], "cache"), "hit"

    try:
        address = provider(cep)
    except CepNotFound:
        return respond(404, {"error": "CEP not found"}), "not_found"
    except UpstreamUnavailable:
        return respond(503, {"error": "Address provider unavailable; please retry later"}), "upstream_error"

    expires_at = int(clock()) + ttl_seconds
    try:
        table.put_item(Item={"cep": cep, "address": address, "expiresAt": expires_at})
    except (BotoCoreError, ClientError):
        return address_response(cep, address, None, "viacep"), "cache_write_error"
    return address_response(cep, address, expires_at, "viacep"), "miss"


def emit_metrics(event, status, outcome, elapsed_ms):
    upstream_called = outcome in ("miss", "not_found", "upstream_error", "cache_write_error")
    metrics = {
        "CacheHit": int(outcome == "hit"),
        "CacheMiss": int(upstream_called),
        "UpstreamCall": int(upstream_called),
        "UpstreamFailure": int(outcome == "upstream_error"),
        "CacheFailure": int(outcome in ("cache_error", "cache_write_error")),
    }
    units = {name: "Count" for name in metrics}
    if outcome in ("hit", "miss"):
        latency_name = "CacheHitLatency" if outcome == "hit" else "CacheMissLatency"
        metrics[latency_name] = elapsed_ms
        units[latency_name] = "Milliseconds"
    print(json.dumps({
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": "CepLookupLab",
                "Dimensions": [["Lab"]],
                "Metrics": [{"Name": name, "Unit": units[name]} for name in metrics],
            }],
        },
        "Lab": os.environ["LAB_NAME"],
        "event": "cep_lookup",
        "requestId": event.get("requestContext", {}).get("requestId", ""),
        "outcome": outcome,
        "status": status,
        **metrics,
    }))


def lambda_handler(event, context):
    started = time.perf_counter()
    table = boto3.resource("dynamodb").Table(os.environ["CACHE_TABLE"])
    result, outcome = handle(event, table, int(os.environ["CACHE_TTL_SECONDS"]))
    emit_metrics(event, result["statusCode"], outcome, round((time.perf_counter() - started) * 1000, 2))
    return result
