"""研发派单配置与 Codex 收件的确定性回归，不执行产品或调用模型。"""
import importlib.util
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("role_session", ROOT / "eval/runner/role_session.py")
roles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roles)


class RoleRouting(unittest.TestCase):
    def test_role_defaults(self):
        root_pair = roles.model_pair(tomllib.loads((ROOT / ".codex/config.toml").read_text()))
        self.assertTrue(all(root_pair))
        for path in (ROOT / ".codex/agents").glob("*.toml"):
            cfg = tomllib.loads(path.read_text())
            pair = roles.model_pair(cfg)
            self.assertEqual(cfg["name"], path.stem)
            self.assertTrue(all(pair))

    def test_dispatch_allows_configured_and_overridden_models(self):
        model, effort = roles.DEFAULT_MODEL
        cfg = {"name": "dev_f", "model": model, "model_reasoning_effort": effort}
        ticket = {"role": "dev_f"}
        with patch.object(roles, "_resolve_codex_bin", return_value="codex"), patch.object(roles.subprocess, "run") as cli:
            cli.return_value.stdout = json.dumps({"models": [
                {"slug": model, "supported_reasoning_levels": [{"effort": effort}]},
                {"slug": "gpt-6.2-astra", "supported_reasoning_levels": [{"effort": "medium"}, {"effort": "xhigh"}]},
            ]})
            self.assertEqual(roles.select_model(ticket, cfg)["selected"], (model, effort))
            overridden = roles.select_model(dict(ticket, modelOverride={"model": "gpt-6.2-astra", "effort": "medium"}), cfg)
            self.assertEqual(overridden["selected"], ("gpt-6.2-astra", "medium"))
            self.assertEqual(overridden["parent"], ("gpt-6.2-astra", "medium"))
            self.assertEqual(overridden["reason"], "model_override")
            with self.assertRaises(ValueError):
                roles.select_model(dict(ticket, modelOverride="bad"), cfg)
            with self.assertRaises(ValueError):
                roles.select_model(dict(ticket, modelOverride={"model": "unknown-model"}), cfg)
            cli.return_value.stdout = json.dumps({"models": [
                {"slug": model, "supported_reasoning_levels": [{"effort": "low"}]}
            ]})
            with self.assertRaises(ValueError):
                roles.select_model(ticket, cfg)
            skipped = roles.select_model(dict(ticket, modelOverride={"model": "custom-model", "effort": "low"}, skipCatalogCheck=True), cfg)
            self.assertEqual(skipped["selected"], ("custom-model", "low"))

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
