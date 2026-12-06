"""DEV-F public synthetic checks, all through the documented CLI."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VERSION = "M1-T00.02-v1"
URL = "https://fixture.invalid/v1/tiles"


class PublicChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("DATASET_TEST_DIR"))
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.state = self.work / "state.sqlite"
        self.next_trace = 0

    def invoke(self, request, *options, code=0):
        cmd = [sys.executable, "-I", "-S", "-B", str(ROOT / "cli.py"), *map(str, options)]
        proc = subprocess.run(cmd, input=json.dumps(request), text=True, capture_output=True)
        self.assertEqual(proc.returncode, code, (proc.stdout, proc.stderr))
        return json.loads(proc.stdout)

    def update(self, op, base, **args):
        return self.invoke(dict(op=op, version=VERSION, baseRevision=base, **args), "--state", self.state)

    def stats(self, **args):
        return self.invoke(dict(op="stats", **args), "--state", self.state)

    def test_atomic_family_partition_and_history(self):
        initial = self.stats()
        self.assertEqual(initial["independent"]["total"], {"families": 2, "samples": 6})
        split = self.update("partition", 1, assignments={"dune-renamed": "holdout"})
        self.assertEqual(split["mismatches"], ["family_split"])
        self.assertEqual(self.stats(), initial)
        assignments = {s: "benchmark" for s, fid in initial["members"].items() if fid == "dune"}
        legal = self.update("partition", 1, assignments=assignments)
        self.assertEqual(legal["families"]["dune"], "benchmark")
        self.assertEqual(legal["independent"]["benchmark"], {"families": 2, "samples": 6})
        self.assertEqual(self.update("partition", 1, assignments=assignments)["mismatches"], ["stale_version"])
        self.assertEqual(self.stats(revision=1), initial)

    def test_exposure_reserve_and_independent_statistics(self):
        initial = self.stats()
        after = self.update("expose", 1, sampleId="coral-nested")
        self.assertEqual(after["families"]["coral"], "retired")
        self.assertEqual(after["families"]["dune"], "holdout")
        self.assertEqual(after["event"]["replacementFrom"], "reserve")
        self.assertEqual(after["independent"], initial["independent"])
        self.assertEqual(after["independent"]["holdout"]["samples"], 3)
        active = [s for s, f in after["members"].items() if after["families"][f] == "holdout"]
        self.assertEqual(set(active), {"dune-original", "dune-renamed", "dune-nested"})
        self.assertEqual(self.update("expose", 2, sampleId="coral-original")["mismatches"], ["already_retired"])
        self.assertEqual(self.stats(), after)

    def test_independent_to_development_requires_expose(self):
        for fid, group in [("birch", "benchmark"), ("coral", "holdout")]:
            with self.subTest(group=group):
                self.state = self.work / (group + ".sqlite")
                before = self.stats()
                assignments = {s: "development" for s, f in before["members"].items() if f == fid}
                denied = self.update("partition", 1, assignments=assignments)
                self.assertEqual(denied["status"], "REJECTED")
                self.assertEqual(denied["mismatches"], ["use_expose"])
                self.assertEqual(denied["revision"], 1)
                self.assertEqual(self.stats(), before)

                after = self.update("expose", 1, sampleId=fid + "-renamed")
                self.assertEqual(after["families"][fid], "retired")
                self.assertEqual(after["event"]["from"], group)
                self.assertEqual(after["families"][after["event"]["replacement"]], group)
                self.assertEqual(after["pendingReplacements"], {})
                self.assertEqual(after["independent"], before["independent"])
                self.assertEqual(self.stats(revision=1), before)

    def test_mixed_partition_rejected_then_expose_without_reserve(self):
        before = self.stats()
        # Both reserves acquire a partition. A later exposure cannot reuse either one.
        new_groups = {"dune": "development", "elm": "benchmark"}
        assignments = {s: new_groups[f] for s, f in before["members"].items() if f in new_groups}
        assigned = self.update("partition", 1, assignments=assignments)
        self.assertEqual(assigned["status"], "OK")
        mixed = {"coral": "benchmark", "elm": "development"}
        denied = self.update("partition", 2, assignments={
            s: mixed[f] for s, f in assigned["members"].items() if f in mixed})
        self.assertEqual(denied["status"], "REJECTED")
        self.assertEqual(denied["mismatches"], ["use_expose"])
        self.assertEqual(self.stats(), assigned)
        after = self.update("expose", 2, sampleId="elm-nested")
        self.assertEqual(after["families"]["elm"], "retired")
        self.assertIsNone(after["event"]["replacement"])
        self.assertEqual(after["pendingReplacements"], {"elm": "benchmark"})
        self.assertEqual(after["independent"], before["independent"])
        self.assertEqual(self.stats(revision=2), assigned)

    def test_retire_even_when_pool_empty_then_supplement_once(self):
        self.update("expose", 1, sampleId="dune-renamed")
        self.update("expose", 2, sampleId="elm-original")
        after = self.update("expose", 3, sampleId="coral-original")
        self.assertEqual(after["pendingReplacements"], {"coral": "holdout"})
        self.assertEqual(after["independent"]["holdout"], {"families": 0, "samples": 0})
        args = dict(retiredFamilyId="coral", familyId="quartz", sampleIds=["coral-original"])
        self.assertEqual(self.update("supplement", 4, **args)["mismatches"], ["reused_identity"])
        args["sampleIds"] = ["quartz-new"]
        result = self.update("supplement", 4, **args)
        self.assertEqual(result["pendingReplacements"], {})
        self.assertEqual(result["independent"]["holdout"], {"families": 1, "samples": 1})
        self.assertEqual(result["event"]["replacementFrom"], "new_family")
        self.assertEqual(self.update("supplement", 5, **args)["mismatches"], ["no_pending_replacement"])
        self.assertNotIn("quartz-new", self.stats(revision=4)["members"])

    def test_single_winner_concurrent_edit(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda s: self.update("expose", 1, sampleId=s),
                                    ("coral-original", "birch-original")))
        self.assertCountEqual([r["status"] for r in results], ["OK", "REJECTED"])
        self.assertEqual(self.stats()["revision"], 2)

    def test_previously_developed_family_cannot_enter_holdout(self):
        assignments = {s: "holdout" for s, f in self.stats()["members"].items() if f == "amber"}
        result = self.update("partition", 1, assignments=assignments)
        self.assertEqual(result["mismatches"], ["prior_exposure"])

    def mock(self, requests, scenario="by-query", contract=None):
        self.next_trace += 1
        trace = self.work / ("trace-%d.json" % self.next_trace)
        args = ["--trace", trace]
        if contract:
            args.extend(["--contract", contract])
        result = self.invoke(dict(op="mock", runId="public-run", scenario=scenario, requests=requests), *args)
        actual = json.loads(trace.read_text(), parse_float=Decimal)
        self.assertEqual(actual["mode"], "Mock")
        self.assertEqual(actual["runId"], "public-run")
        self.assertEqual(actual["version"], result["version"])
        return result, actual["calls"]

    def test_same_response_different_method_and_location(self):
        get = {"method": "GET", "url": "HTTPS://FIXTURE.INVALID:443/v1/tiles?tile=blue"}
        post = {"method": "POST", "url": URL, "headers": {"Content-Type": "application/json"},
                "body": '{"tile":"blue"}'}
        correct, calls = self.mock([get])
        self.assertEqual(correct["status"], "OK")
        self.assertEqual(calls[0]["address"], URL)
        self.assertEqual(calls[0]["query"], {"tile": ["blue"]})
        self.assertEqual(self.mock([post], "by-json")[0]["status"], "OK")
        wrong, changed = self.mock([post])
        self.assertEqual(changed[0]["response"], calls[0]["response"])
        self.assertEqual(changed[0]["wireBody"], post["body"])
        self.assertEqual(wrong["mismatches"], ["calls[0].method", "calls[0].query",
                                              "calls[0].headers", "calls[0].body"])
        self.assertNotIn("blue", json.dumps(wrong))

    def test_individual_wire_mismatches(self):
        good = {"method": "GET", "url": URL + "?tile=blue"}
        for request, field in [(dict(good, method="POST"), "method"),
                               (dict(good, url=URL + "2?tile=blue"), "address"),
                               (dict(good, url=URL + "?tile=red"), "query"),
                               (dict(good, url=URL + "?tile=blue&tile=blue"), "query"),
                               (dict(good, headers={"X-Tile": "blue"}), "headers")]:
            with self.subTest(field=field):
                self.assertIn("calls[0]." + field, self.mock([request])[0]["mismatches"])
        for sequence in ([], [good, good]):
            result, calls = self.mock(sequence)
            self.assertEqual(result["mismatches"], ["count"])
            self.assertEqual(len(calls), len(sequence))

    def test_query_form_and_json_are_distinct(self):
        post = {"method": "POST", "url": URL, "headers": {"Content-Type": "application/x-www-form-urlencoded"},
                "body": "tile=blue"}
        result, calls = self.mock([post], "by-json")
        self.assertIn("calls[0].body", result["mismatches"])
        self.assertEqual(calls[0]["body"], {"kind": "form", "value": {"tile": ["blue"]}})

    def test_malformed_json_keeps_wire_evidence(self):
        post = {"method": "POST", "url": URL, "headers": {"Content-Type": "application/json"},
                "body": '{"broken":'}
        result, calls = self.mock([post], "by-json")
        self.assertEqual(result["mismatches"], ["calls[0].body"])
        self.assertEqual(calls[0]["body"], {"kind": "invalid_json"})
        self.assertEqual(calls[0]["wireBody"], post["body"])

    def test_external_contract_and_trace_exclusive_create(self):
        contract = json.loads((ROOT / "mock-contract.json").read_text())
        want = contract["scenarios"]["by-json"][0]
        want["body"]["value"] = {"tile": True}
        path = self.work / "synthetic-contract.json"
        path.write_text(json.dumps(contract))
        post = {"method": "POST", "url": URL, "headers": {"Content-Type": "application/json"},
                "body": '{"tile":1}'}
        self.assertEqual(self.mock([post], "by-json", path)[0]["mismatches"], ["calls[0].body"])
        trace = self.work / "trace-1.json"
        before = trace.read_bytes()
        self.assertEqual(self.invoke(dict(op="mock", runId="duplicate", scenario="by-json",
                                          requests=[post]), "--trace", trace, code=2),
                         {"error": "INVALID_INPUT"})
        self.assertEqual(trace.read_bytes(), before)

    def test_exact_json_numbers_from_contract_through_trace(self):
        contract = json.loads((ROOT / "mock-contract.json").read_text())
        want = contract["scenarios"]["by-json"][0]
        path = self.work / "numbers.json"
        for expected, actual, matches in [
            ("1.00000000000000001", "1.00000000000000002", False),
            ("9007199254740993", "9007199254740993.0", True),
            ("1.00", "1", True),
            ("-0.000", "0e99", True),
            ("123.40000000000000000000000000001", "12340000000000000000000000000001e-29", True),
            ("1e400", "10e399", True),
            ("0", "1e-400", False),
            ("1.0", "true", False),
            ("true", "1.0", False),
            ('"1"', "1", False),
        ]:
            with self.subTest(expected=expected, actual=actual):
                want["body"]["value"] = {"points": ["NUMBER_TOKEN"]}
                contract["fixtures"][URL] = {"value": "NUMBER_TOKEN"}
                # Inject literal tokens so constructing the fixture cannot round the test inputs.
                path.write_text(json.dumps(contract).replace('"NUMBER_TOKEN"', expected))
                post = {"method": "POST", "url": URL, "headers": {"Content-Type": "application/json"},
                        "body": '{"points":[' + actual + ']}'}
                result, calls = self.mock([post], "by-json", path)
                self.assertEqual(result["mismatches"], [] if matches else ["calls[0].body"])
                self.assertEqual(result["status"], "OK" if matches else "REJECTED")
                self.assertEqual(calls[0]["wireBody"], post["body"])
                for observed, token in [(calls[0]["body"]["value"]["points"][0], actual),
                                        (calls[0]["response"]["data"]["value"], expected)]:
                    parsed = json.loads(token, parse_float=Decimal)
                    self.assertEqual(observed, parsed)
                    self.assertEqual(isinstance(observed, bool), isinstance(parsed, bool))

    def test_failed_query_preserves_calls_up_to_decode_error(self):
        first = {"method": "POST", "url": URL, "headers": {"Content-Type": "application/json"},
                 "body": '{"tile":"blue"}'}
        bad = {"method": "GET", "url": URL + "?tile=%ff"}
        trace = self.work / "decode-error.json"
        result = self.invoke(dict(op="mock", runId="public-decode", scenario="by-json",
                                  requests=[first, bad, first]), "--trace", trace, code=2)
        self.assertEqual(result, {"error": "INVALID_INPUT"})
        record = json.loads(trace.read_text())
        self.assertEqual(record["runId"], "public-decode")
        self.assertEqual(record["mode"], "Mock")
        completed, failed = record["calls"]
        self.assertEqual(completed["method"], first["method"])
        self.assertEqual(completed["wireBody"], first["body"])
        self.assertEqual(completed["response"], {"status": 200, "data": {"items": ["public-tile"]}})
        self.assertEqual(failed["method"], bad["method"])
        self.assertEqual(failed["address"], URL)
        self.assertEqual(failed["url"], bad["url"])
        self.assertEqual(failed["error"], {"field": "query", "code": "invalid_utf8"})
        self.assertIsNone(failed["response"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
