"""研发派单配置与 Codex 收件的确定性回归，不执行产品或调用模型。"""
import importlib.util
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("role_session", ROOT / "tools/development/role_session.py")
roles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roles)


class RoleRouting(unittest.TestCase):
    def test_role_defaults(self):
        expected = ("gpt-6.2-sol", "high")
        self.assertEqual(roles.PARENT, expected)
        self.assertEqual(roles.model_pair(tomllib.loads((ROOT / ".codex/config.toml").read_text())), expected)
        for path in (ROOT / ".codex/agents").glob("*.toml"):
            cfg = tomllib.loads(path.read_text())
            self.assertEqual((cfg["name"], roles.model_pair(cfg)), (path.stem, expected))

    def test_dispatch_requires_exact_catalog_entry_and_rejects_overrides(self):
        model, effort = roles.RESEARCH_MODEL
        cfg = {"name": "dev_f", "model": model, "model_reasoning_effort": effort}
        ticket = {"role": "dev_f"}
        with patch.object(roles.subprocess, "run") as cli:
            cli.return_value.stdout = json.dumps({"models": [
                {"slug": model, "supported_reasoning_levels": [{"effort": effort}]}
            ]})
            self.assertEqual(roles.select_model(ticket, cfg)["selected"], (model, effort))
            for override in ({"model": "gpt-6.2-astra"}, {"effort": "xhigh"}, {"model": model, "effort": effort}):
                with self.subTest(override=override), self.assertRaises(ValueError):
                    roles.select_model(dict(ticket, modelOverride=override), cfg)
            for change in ({"model": "gpt-6.2-astra"}, {"model_reasoning_effort": "low"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    roles.select_model(ticket, cfg | change)
            cli.return_value.stdout = json.dumps({"models": [
                {"slug": model, "supported_reasoning_levels": [{"effort": "low"}]}
            ]})
            with self.assertRaises(ValueError):
                roles.select_model(ticket, cfg)

    def test_observed_route_is_bound_to_both_threads(self):
        selection = {"parent": ["gpt-6.2-astra", "xhigh"], "selected": ["gpt-6-luna", "low"]}
        events = []
        for thread, pair in (("p", selection["parent"]), ("c", selection["selected"])):
            events.extend([["codex.conversation_starts", thread, pair[0], pair[0], pair[1]],
                           ["codex.sse_event", thread, pair[0], pair[0], ""]])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "model-selection.json").write_text(json.dumps(selection))
            log = path / "model-events.jsonl"
            def write(rows):
                log.write_text("".join(json.dumps(row) + "\n" for row in rows))
            write(events)
            self.assertEqual(roles.verify_models(path, "p", "c")["observed"]["child"], selection["selected"])
            for wrong in (events[:-1], events[1:], events + [["codex.sse_event", "c", "gpt-6.2-astra", "gpt-6.2-astra", ""]],
                          events + [["codex.conversation_starts", "c", "gpt-6-luna", "gpt-6-luna", "high"]],
                          events + [["codex.sse_event", "other", "gpt-6-luna", "gpt-6-luna", ""]]):
                write(wrong)
                with self.assertRaises(ValueError):
                    roles.verify_models(path, "p", "c")


    def test_native_subject_must_match_the_sealed_configuration(self):
        pair = list(roles.RESEARCH_MODEL)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "model-selection.json").write_text(json.dumps({"selected": pair}))
            log = path / "model-events.jsonl"
            observed = [["codex.conversation_starts", "s", pair[0], pair[0], pair[1]],
                        ["codex.sse_event", "s", pair[0], pair[0], ""]]
            log.write_text("".join(json.dumps(row) + "\n" for row in observed))
            self.assertEqual(roles.verify_subject_model(path, "s")["observed"]["subject"], pair)
            log.write_text(json.dumps(observed[0]) + "\n")
            with self.assertRaises(ValueError):
                roles.verify_subject_model(path, "s")
