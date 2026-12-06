"""In-process, read-only transport. It never opens a socket."""
import json
import os
import re
from decimal import Decimal
from urllib.parse import parse_qsl, urlsplit, urlunsplit
from urllib.request import Request

from families import identifier, require


class JsonNumber:
    """Keep the decoder's number token for the trace and its exact value for comparison."""

    def __init__(self, token):
        self.token = token
        mantissa, _, exponent = token.lower().partition("e")
        whole, _, fraction = mantissa.lstrip("-").partition(".")
        digits = (whole + fraction).lstrip("0")
        coefficient = digits.rstrip("0")
        # Move trailing zeroes into the exponent without expanding or rounding the number.
        if coefficient:
            power = int(Decimal(exponent or "0")) - len(fraction) + len(digits) - len(coefficient)
            self.value = (mantissa.startswith("-"), coefficient, power)
        else:
            self.value = (False, "0", 0)

    def __eq__(self, other):
        if type(other) in (int, float):
            other = JsonNumber(json.dumps(other, allow_nan=False))
        if isinstance(other, JsonNumber):
            return self.value == other.value
        return NotImplemented


def load_mock_json(raw):
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_number,
                      parse_int=JsonNumber, parse_float=JsonNumber)


def trace_json(value):
    if isinstance(value, JsonNumber):
        return value.token
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(k) + ":" + trace_json(v) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(trace_json(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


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
    return urlunsplit((parts.scheme, host, parts.path or "/", "", "")), parts.query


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
        method = request.get_method()
        headers = {k.lower(): v for k, v in request.header_items()}
        call = {"method": method, "url": request.full_url, "address": None, "query": None,
                "headers": headers, "body": None, "wireBody": None, "response": None}
        self.calls.append(call)
        if request.data is not None:
            try:
                call["wireBody"] = request.data.decode("utf-8")
            except UnicodeDecodeError:
                call["error"] = {"field": "wireBody", "code": "invalid_utf8"}
                raise
        try:
            address, query = target(request.full_url)
        except ValueError:
            call["error"] = {"field": "address", "code": "invalid_address"}
            raise
        call["address"] = address
        try:
            call["query"] = fields(query)
        except UnicodeDecodeError:
            call["error"] = {"field": "query", "code": "invalid_utf8"}
            raise
        raw = call["wireBody"]
        if raw is not None:
            media = headers.get("content-type", "").partition(";")[0].strip().lower()
            if media == "application/json":
                try:
                    call["body"] = {"kind": "json", "value": load_mock_json(raw)}
                except ValueError:
                    call["body"] = {"kind": "invalid_json"}
            elif media == "application/x-www-form-urlencoded":
                try:
                    call["body"] = {"kind": "form", "value": fields(raw)}
                except UnicodeDecodeError:
                    call["error"] = {"field": "body", "code": "invalid_utf8"}
                    raise
            else:
                call["body"] = {"kind": "text", "value": raw}
        status = 405 if method not in ("GET", "POST") else 200 if address in self.fixtures else 404
        response = {"status": status, "data": self.fixtures[address] if status == 200 else None}
        call["response"] = response
        return response


def invalid_number(value):
    raise ValueError("non-finite JSON number")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def same_json(left, right):
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same_json(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    # In-process callers can supply native Python numbers in the contract.
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    return left == right


def verify(expected, calls):
    issues = [] if len(expected) == len(calls) else ["count"]
    for i, (want, actual) in enumerate(zip(expected, calls)):
        for name in ("method", "address", "query", "headers", "body"):
            if not same_json(actual[name], want[name]):
                issues.append("calls[%d].%s" % (i, name))
        if actual["response"]["status"] != 200:
            issues.append("calls[%d].response.status" % i)
    return issues


def mock_run(request, contract, trace):
    require(contract["mode"] == "Mock" and identifier(contract["version"]))
    require(isinstance(contract["fixtures"], dict) and
            all(target(url) == (url, "") for url in contract["fixtures"]))
    expected = contract["scenarios"][request["scenario"]]
    require(isinstance(expected, list) and expected)
    for want in expected:
        require(set(want) == {"method", "address", "query", "headers", "body"} and
                want["address"] in contract["fixtures"] and want["method"] in ("GET", "POST"))
    require(identifier(request["runId"]) and isinstance(request["requests"], list))
    mock = ReadOnlyMock(contract["fixtures"])
    try:
        for spec in request["requests"]:
            mock.open(build_request(spec))
    finally:
        # An aborted run still owns the evidence for each call that reached the transport.
        if mock.calls or not request["requests"]:
            record = {"caseId": "TC-003", "mode": "Mock", "version": contract["version"],
                      "runId": request["runId"], "scenario": request["scenario"], "calls": mock.calls}
            encoded = trace_json(record) + "\n"
            with open(trace, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                f.write(encoded)
    issues = verify(expected, mock.calls)
    return {"status": "REJECTED" if issues else "OK", "caseId": "TC-003", "mode": "Mock",
            "version": contract["version"], "mismatches": issues}
