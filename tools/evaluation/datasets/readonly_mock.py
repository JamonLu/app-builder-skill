"""In-process, read-only transport. It never opens a socket."""
import json
import os
import re
from urllib.parse import parse_qsl, urlsplit, urlunsplit
from urllib.request import Request

from families import identifier, require


def fields(text):
    values = {}
    for name, value in parse_qsl(text, keep_blank_values=True, encoding="utf-8", errors="strict"):
        values.setdefault(name, []).append(value)
    return values


def target(url):
    require(identifier(url) and not any(c.isspace() or ord(c) < 32 for c in url))
    parts = urlsplit(url)
    require(parts.scheme in ("http", "https") and parts.hostname and parts.username is None
            and "#" not in url and "\\" not in url)
    host = parts.hostname.lower()
    if ":" in host:
        host = "[" + host + "]"
    port = parts.port
    if port is not None and port != {"http": 80, "https": 443}[parts.scheme]:
        host += ":" + str(port)
    return urlunsplit((parts.scheme, host, parts.path or "/", "", "")), fields(parts.query)


def build_request(spec):
    require(isinstance(spec, dict) and set(spec) <= {"method", "url", "headers", "body"})
    method = spec["method"]
    require(isinstance(method, str) and re.fullmatch(r"[A-Z]+", method))
    headers = spec.get("headers", {})
    require(isinstance(headers, dict) and all(identifier(k) and isinstance(v, str)
                                               for k, v in headers.items()))
    require(len({k.lower() for k in headers}) == len(headers))
    body = spec.get("body")
    require(body is None or isinstance(body, str))
    return Request(spec["url"], data=body.encode("utf-8") if body is not None else None,
                   headers=headers, method=method)


class ReadOnlyMock:
    def __init__(self, fixtures):
        self.fixtures = fixtures
        self.calls = []

    def open(self, request):
        address, query = target(request.full_url)
        method = request.get_method()
        headers = {k.lower(): v for k, v in request.header_items()}
        body = None
        if request.data is not None:
            raw = request.data.decode("utf-8")
            media = headers.get("content-type", "").partition(";")[0].strip().lower()
            if media == "application/json":
                try:
                    value = json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_number)
                    body = {"kind": "json", "value": value}
                except ValueError:
                    body = {"kind": "invalid_json"}
            elif media == "application/x-www-form-urlencoded":
                body = {"kind": "form", "value": fields(raw)}
            else:
                body = {"kind": "text", "value": raw}
        status = 405 if method not in ("GET", "POST") else 200 if address in self.fixtures else 404
        response = {"status": status, "data": self.fixtures[address] if status == 200 else None}
        self.calls.append({"method": method, "address": address, "query": query, "headers": headers,
                           "body": body, "url": request.full_url,
                           "wireBody": None if request.data is None else request.data.decode("utf-8"),
                           "response": response})
        return response


def invalid_number(value):
    raise ValueError("non-finite JSON number")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def verify(expected, calls):
    issues = [] if len(expected) == len(calls) else ["count"]
    for i, (want, actual) in enumerate(zip(expected, calls)):
        for name in ("method", "address", "query", "headers", "body"):
            # JSON encoding preserves the distinction between a boolean and a number.
            if json.dumps(actual[name], sort_keys=True) != json.dumps(want[name], sort_keys=True):
                issues.append("calls[%d].%s" % (i, name))
        if actual["response"]["status"] != 200:
            issues.append("calls[%d].response.status" % i)
    return issues


def mock_run(request, contract, trace):
    require(contract["mode"] == "Mock" and identifier(contract["version"]))
    require(isinstance(contract["fixtures"], dict) and
            all(target(url) == (url, {}) for url in contract["fixtures"]))
    expected = contract["scenarios"][request["scenario"]]
    require(isinstance(expected, list) and expected)
    for want in expected:
        require(set(want) == {"method", "address", "query", "headers", "body"} and
                want["address"] in contract["fixtures"] and want["method"] in ("GET", "POST"))
    require(identifier(request["runId"]) and isinstance(request["requests"], list))
    mock = ReadOnlyMock(contract["fixtures"])
    for spec in request["requests"]:
        mock.open(build_request(spec))
    issues = verify(expected, mock.calls)
    # Each run owns a new trace. Never overwrite a prior run's evidence.
    record = {"caseId": "TC-003", "mode": "Mock", "version": contract["version"],
              "runId": request["runId"], "scenario": request["scenario"], "calls": mock.calls}
    encoded = json.dumps(record, ensure_ascii=True, allow_nan=False) + "\n"
    with open(trace, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(encoded)
    return {"status": "REJECTED" if issues else "OK", "caseId": "TC-003", "mode": "Mock",
            "version": contract["version"], "mismatches": issues}
