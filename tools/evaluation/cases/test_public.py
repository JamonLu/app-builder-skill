"""DEV-F public synthetic checks. Run directly with Python 3."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path


CLI = Path(__file__).with_name("cli.py")
EMPTY = {"expectations": [], "policies": [], "receipts": []}
START = "2031-01-01T03:00:00Z"
END = "2031-01-01T04:00:00Z"
LATER = "2031-01-01T04:00:01Z"
READER = {"id": "reader-α", "role": "review"}
CATEGORIES = [
    ("log", "executor", "written", "purge_log", ["runTag", "eventTag", "summaryTag"]),
    ("screenshot", "quality", "captured", "delete_image", ["assertionTag", "maskedCropTag"]),
    ("score_input", "independent", "exported", "reclaim_score", ["sampleTag", "outputTag", "anchorTag"]),
    ("failure_report", "quality", "generated", "purge_detail", ["assertionTag", "diffTag", "evidenceRef"]),
    ("dev_feedback", "independent", "sent", "recall_feedback", ["locatorTag", "categoryTag", "fixTag"]),
]


def invoke(request, controls=EMPTY, source=None):
    # These small fixtures fit in one pipe write. Pass a separate read-only
    # descriptor as the control file, so tests need no temporary files.
    read_fd, write_fd = os.pipe()
    args = [sys.executable, "-I", "-S", "-B"]
    args += [str(CLI)] if source is None else ["-c", source]
    try:
        with os.fdopen(write_fd, "wb") as stream:
            stream.write(controls if isinstance(controls, bytes) else json.dumps(controls).encode())
        data = request if isinstance(request, bytes) else json.dumps(request).encode()
        run = subprocess.run(args + ["--controls", f"/dev/fd/{read_fd}"], input=data,
                             capture_output=True, pass_fds=(read_fd,), timeout=10)
    finally:
        os.close(read_fd)
    if run.stderr:
        raise AssertionError(run.stderr.decode())
    return run.returncode, json.loads(run.stdout)


def fixture(category=CATEGORIES[0]):
    kind, role, event, action, fields = category
    binding = dict(run="trial", copyId="cp-" + kind, kind=kind, policyRef="p",
                   policyVersion="2", authority="auth", purpose="sample",
                   owner="custodian", ownerRole=role, startEvent=event, startedAt=START)
    content = {field: "synthetic-" + field for field in fields}
    policy = dict(binding, approved=True, recipients=[READER], minimal=content.copy(),
                  action=action, targets=["z-copy", "a-source"], retainHours=1)
    request = dict(op="check", actor=READER, asOf=START, copy=dict(binding, content=content))
    return request, dict(EMPTY, policies=[policy]), policy


def receipt(policy, target, rid, completed=END):
    binding = {key: policy[key] for key in ("run", "copyId", "policyRef", "policyVersion", "action")}
    return dict(binding, target=target, receiptId=rid, completedAt=completed)


class PublicContract(unittest.TestCase):
    def assert_output(self, request, controls, output, source=None):
        self.assertEqual(invoke(request, controls, source), (0, output))

    def assert_denied(self, request, controls, reason, source=None):
        self.assert_output(request, controls, {"status": "DENIED", "reason": reason}, source)

    def test_register_order_filter_and_reasons(self):
        first = dict(caseId="s1", task="t", module="red", version="one", expectationRef="ref1")
        second = dict(first, module="blue", expectationRef="ref2")
        third = dict(first, version="two", expectationRef="ref3")
        good = [first, second, third]
        controls = dict(EMPTY, expectations=[dict(c, producerRole="independent_test") for c in good])
        cards = [{}, dict(first, task=4), dict(first, expectationRef="absent"),
                 dict(first, privateText="discard"), second, first, third]
        rejected = [dict(index=i, reason=r) for i, r in
                    [(0, "MISSING_CASE_ID"), (1, "INVALID_CARD"), (2, "NO_EXPECTATION"), (5, "DUPLICATE")]]
        for query, report in [({}, good), ({"module": "red"}, [first, third]),
                              ({"version": "one"}, [first, second]),
                              ({"module": "red", "version": "two"}, [third])]:
            with self.subTest(query=query):
                self.assert_output(dict(op="register", cards=cards, filter=query), controls,
                                   dict(registered=good, report=report, rejected=rejected))

    def test_expectation_provenance_and_ambiguity(self):
        card = dict(caseId="test", module="m", task="t", version="v", expectationRef="x")
        row = dict(card, producerRole="independent_test")
        for rows in [[], [dict(row, task="other")], [row, dict(row, caseId="other")],
                     [dict(row, producerRole="self")]]:
            self.assert_output(dict(op="register", cards=[card], expectations=[row]),
                               dict(EMPTY, expectations=rows),
                               dict(registered=[], report=[], rejected=[dict(index=0, reason="NO_EXPECTATION")]))

    def test_five_copy_lifecycles(self):
        for category in CATEGORIES:
            with self.subTest(kind=category[0]):
                request, controls, policy = fixture(category)
                self.assert_output(request, controls, dict(status="RELEASED", content=policy["minimal"]))
                self.assert_denied(request, EMPTY, "POLICY")
                self.assert_denied(dict(request, actor=dict(READER, id="other")), controls, "READER")
                self.assert_denied(dict(request, asOf=END), controls, "EXPIRED")
                self.assert_denied(dict(request, copy=dict(request["copy"], content={})), controls, "CONTENT")
                owner = dict(id=policy["owner"], role=policy["ownerRole"])
                dispose = dict(request, op="dispose", actor=owner, copy=dict(request["copy"], content="ignored"))
                self.assert_output(dispose, controls, dict(status="RETAIN"))
                dispose["asOf"] = END
                self.assert_denied(dict(dispose, actor=dict(owner, role="other")), controls, "OWNER")
                records = [receipt(policy, "a-source", "r1"), receipt(policy, "z-copy", "r2")]
                self.assert_output(dict(dispose, receipts=records), dict(controls, receipts=records[:1]),
                                   dict(status="PENDING", action=policy["action"]))
                self.assert_output(dispose, dict(controls, receipts=records),
                                   dict(status="DISPOSED", action=policy["action"], receiptIds=["r2", "r1"]))

    def test_policy_validation(self):
        request, controls, policy = fixture()
        self.assert_denied(dict(request, approved=True, policies=[policy]), EMPTY, "POLICY")
        self.assert_denied(request, dict(controls, policies=[policy, dict(policy, approved=False)]), "POLICY")
        for key in ("run", "copyId", "kind", "policyRef", "policyVersion", "authority", "purpose",
                    "owner", "ownerRole", "startEvent", "startedAt"):
            with self.subTest(binding=key):
                self.assert_denied(dict(request, copy=dict(request["copy"], **{key: "altered"})), controls, "POLICY")
        for key, value in [("approved", 1), ("retainHours", True), ("retainHours", 0),
                           ("action", "altered"), ("targets", []), ("targets", ["t", "t"]),
                           ("targets", [" "]), ("minimal", dict(policy["minimal"], extra="s")),
                           ("minimal", dict(policy["minimal"], runTag=False)), ("recipients", [{}])]:
            with self.subTest(key=key, value=value):
                self.assert_denied(request, dict(controls, policies=[dict(policy, **{key: value})]), "POLICY")
        for key, value in [("kind", "unknown"), ("ownerRole", "wrong"), ("startEvent", "wrong"),
                           ("startedAt", "2031-02-29T03:00:00Z")]:
            self.assert_denied(dict(request, copy=dict(request["copy"], **{key: value})),
                               dict(controls, policies=[dict(policy, **{key: value})]), "POLICY")
        for when in ["2031-01-01T02:59:59Z", "2031-01-01T03:00:00+00:00"]:
            self.assert_denied(dict(request, asOf=when), controls, "POLICY")

    def test_release_reason_precedence(self):
        request, controls, policy = fixture()
        for content in [{}, dict(policy["minimal"], extra="marker"), dict(policy["minimal"], runTag="changed")]:
            changed = dict(request, copy=dict(request["copy"], content=content))
            self.assert_denied(changed, controls, "CONTENT")
            expired = dict(changed, asOf=END)
            self.assert_denied(expired, controls, "EXPIRED")
            self.assert_denied(dict(expired, actor=dict(READER, role="other")), controls, "READER")

    def test_receipt_binding_window_and_order(self):
        request, controls, policy = fixture()
        req = dict(request, op="dispose", actor=dict(id=policy["owner"], role=policy["ownerRole"]), asOf=LATER)
        first = receipt(policy, "z-copy", "z9")
        second = receipt(policy, "a-source", "a0", LATER)
        for field, value in [("completedAt", START), ("completedAt", "2031-01-01T04:00:02Z"),
                             ("completedAt", "invalid"), ("target", "wrong"), ("run", "wrong"),
                             ("copyId", "wrong"), ("policyRef", "wrong"), ("policyVersion", "wrong"),
                             ("action", "wrong"), ("receiptId", " ")]:
            with self.subTest(field=field, value=value):
                controls["receipts"] = [first, dict(second, **{field: value})]
                self.assert_output(req, controls, dict(status="PENDING", action=policy["action"]))
        controls["receipts"] = [second, first, dict(first, receiptId="z1"),
                                dict(first, receiptId="a1", completedAt=LATER)]
        self.assert_output(req, controls, dict(status="DISPOSED", action=policy["action"], receiptIds=["z1", "a0"]))

    def test_invalid_input(self):
        register = dict(op="register", cards=[])
        for request, controls in [(b"\xff", EMPTY), (b"{", EMPTY), ([], EMPTY),
                                  (dict(op="reconcile"), EMPTY), (register, b"{"), (register, {}),
                                  (dict(register, filter=[]), EMPTY), (dict(register, filter={"x": "m"}), EMPTY),
                                  (dict(register, filter={"version": False}), EMPTY)]:
            self.assertEqual(invoke(request, controls), (2, {"error": "INVALID_INPUT"}))

    def test_expiry_source_mutation(self):
        source = CLI.read_text(encoding="utf-8")
        condition = "elapsed_seconds(started, as_of) >= lifetime"
        self.assertEqual(source.count(condition), 1)
        request, controls, _ = fixture()
        request["asOf"] = END
        self.assert_denied(request, controls, "EXPIRED")
        mutant = source.replace(condition, condition.replace(">=", ">"))
        outcome = invoke(request, controls, mutant)
        self.assertEqual(outcome, (0, {"status": "RELEASED", "content": request["copy"]["content"]}))
        with self.assertRaises(AssertionError):
            self.assertEqual(outcome, (0, {"status": "DENIED", "reason": "EXPIRED"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
