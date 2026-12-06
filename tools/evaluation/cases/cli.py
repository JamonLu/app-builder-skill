"""WP00 public case registration and evidence-copy checks."""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path


CARD_FIELDS = ("caseId", "task", "module", "version", "expectationRef")
POLICY_KEY = ("run", "copyId", "policyRef", "policyVersion")
BOUND_FIELDS = POLICY_KEY + (
    "kind", "authority", "purpose", "owner", "ownerRole", "startEvent", "startedAt",
)
# kind -> owner role, start event, action, approved content field names
COPY_RULES = {
    "log": ("executor", "written", "purge_log", {"runTag", "eventTag", "summaryTag"}),
    "screenshot": ("quality", "captured", "delete_image", {"assertionTag", "maskedCropTag"}),
    "score_input": ("independent", "exported", "reclaim_score", {"sampleTag", "outputTag", "anchorTag"}),
    "failure_report": ("quality", "generated", "purge_detail", {"assertionTag", "diffTag", "evidenceRef"}),
    "dev_feedback": ("independent", "sent", "recall_feedback", {"locatorTag", "categoryTag", "fixTag"}),
}


def identifier(value):
    return isinstance(value, str) and bool(value.strip())


def same_fields(left, right, fields):
    return all(left.get(field) == right.get(field) for field in fields)


def register(request, controls):
    cards = request.get("cards")
    query = request.get("filter", {})
    if not isinstance(cards, list) or not all(isinstance(card, dict) for card in cards):
        raise ValueError("cards")
    if (not isinstance(query, dict) or query.keys() - {"module", "version"}
            or not all(identifier(value) for value in query.values())):
        raise ValueError("filter")

    expectations = {}
    for row in controls["expectations"]:
        ref = row.get("expectationRef")
        if identifier(ref):
            expectations.setdefault(ref, []).append(row)

    registered, rejected = [], []
    seen = set()
    for index, card in enumerate(cards):
        key = tuple(card.get(field) for field in ("module", "version", "caseId"))
        ref = card.get("expectationRef")
        matches = expectations.get(ref, []) if identifier(ref) else []
        if not identifier(card.get("caseId")):
            reason = "MISSING_CASE_ID"
        elif not all(identifier(card.get(field)) for field in ("task", "module", "version")):
            reason = "INVALID_CARD"
        elif (len(matches) != 1 or matches[0].get("producerRole") != "independent_test"
              or not same_fields(card, matches[0], CARD_FIELDS)):
            reason = "NO_EXPECTATION"
        elif key in seen:
            reason = "DUPLICATE"
        else:
            registered.append({field: card[field] for field in CARD_FIELDS})
            seen.add(key)
            continue
        rejected.append({"index": index, "reason": reason})

    report = [row for row in registered if same_fields(row, query, query)]
    return {"registered": registered, "rejected": rejected, "report": report}


def utc_second(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        return None
    try:
        return datetime.fromisoformat(value[:-1])
    except ValueError:
        return None


def principal(value):
    return (isinstance(value, dict) and identifier(value.get("id"))
            and identifier(value.get("role")))


def resolve_policy(copy, policies):
    if not isinstance(copy, dict) or not all(identifier(copy.get(key)) for key in BOUND_FIELDS):
        return None
    matches = [row for row in policies if same_fields(row, copy, POLICY_KEY)]
    if len(matches) != 1:
        return None
    policy = matches[0]
    rule = COPY_RULES.get(copy["kind"])
    if not rule or policy.get("approved") is not True or not same_fields(policy, copy, BOUND_FIELDS):
        return None
    role, event, action, fields = rule
    if (copy["ownerRole"], copy["startEvent"], policy.get("action")) != (role, event, action):
        return None

    minimal = policy.get("minimal")
    recipients = policy.get("recipients")
    hours = policy.get("retainHours")
    targets = policy.get("targets")
    if (not isinstance(minimal, dict) or minimal.keys() != fields
            or not all(identifier(value) for value in minimal.values())):
        return None
    if not isinstance(recipients, list) or not all(principal(person) for person in recipients):
        return None
    if type(hours) is not int or hours <= 0:
        return None
    if (not isinstance(targets, list) or not targets or not all(identifier(t) for t in targets)
            or len(set(targets)) != len(targets)):
        return None
    return policy


def elapsed_seconds(started, when):
    elapsed = when - started
    return elapsed.days * 86400 + elapsed.seconds


def disposition(policy, receipts, started, as_of, lifetime):
    action = policy["action"]
    targets = set(policy["targets"])
    earliest = {}
    for row in receipts:
        target = row.get("target")
        if (not identifier(target) or target not in targets or row.get("action") != action
                or not same_fields(row, policy, POLICY_KEY) or not identifier(row.get("receiptId"))):
            continue
        completed = utc_second(row.get("completedAt"))
        if completed is None or completed > as_of or elapsed_seconds(started, completed) < lifetime:
            continue
        candidate = completed, row["receiptId"]
        if target not in earliest or candidate < earliest[target]:
            earliest[target] = candidate

    if earliest.keys() != targets:
        return {"status": "PENDING", "action": action}
    return {"status": "DISPOSED", "action": action,
            "receiptIds": [earliest[target][1] for target in policy["targets"]]}


def denied(reason):
    return {"status": "DENIED", "reason": reason}


def evidence(request, controls):
    copy = request.get("copy")
    policy = resolve_policy(copy, controls["policies"])
    if policy is None:
        return denied("POLICY")
    started = utc_second(policy["startedAt"])
    as_of = utc_second(request.get("asOf"))
    if started is None or as_of is None or as_of < started:
        return denied("POLICY")

    actor = request.get("actor")
    lifetime = policy["retainHours"] * 3600
    expired = elapsed_seconds(started, as_of) >= lifetime
    if request["op"] == "check":
        if not principal(actor) or not any(same_fields(actor, p, ("id", "role")) for p in policy["recipients"]):
            return denied("READER")
        if expired:
            return denied("EXPIRED")
        if copy.get("content") != policy["minimal"]:
            return denied("CONTENT")
        return {"status": "RELEASED", "content": policy["minimal"]}

    if not principal(actor) or (actor["id"], actor["role"]) != (policy["owner"], policy["ownerRole"]):
        return denied("OWNER")
    if not expired:
        return {"status": "RETAIN"}
    return disposition(policy, controls["receipts"], started, as_of, lifetime)


def reject_constant(value):
    raise ValueError(value)


def read_json(data):
    return json.loads(data.decode("utf-8"), parse_constant=reject_constant)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--controls", required=True, type=Path)
    args = parser.parse_args()
    try:
        controls = read_json(args.controls.read_bytes())
        if not isinstance(controls, dict):
            raise ValueError("controls")
        for name in ("expectations", "policies", "receipts"):
            rows = controls.get(name)
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise ValueError(name)
        request = read_json(sys.stdin.buffer.read())
        if not isinstance(request, dict):
            raise ValueError("request")
        if request.get("op") == "register":
            result = register(request, controls)
        elif request.get("op") in ("check", "dispose"):
            result = evidence(request, controls)
        else:
            raise ValueError("op")
    except (OSError, ValueError, RecursionError):
        print('{"error":"INVALID_INPUT"}')
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
