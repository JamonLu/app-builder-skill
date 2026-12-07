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
        groups = {
            ("gpt-6.1-terra", "low"): ("dev_a", "dev_b", "dev_c", "independent_acceptance"),
            ("gpt-6-luna", "low"): ("dev_d", "dev_e", "dev_f", "independent_test"),
            ("gpt-6.1-terra", "medium"): ("independent_review",),
            ("gpt-6.2-astra", "high"): ("independent_eval", "eval_subject"),
        }
        self.assertEqual(roles.model_pair(tomllib.loads((ROOT / ".codex/config.toml").read_text())), roles.PARENT)
        for pair, names in groups.items():
            for name in names:
                cfg = tomllib.loads((ROOT / ".codex/agents" / (name + ".toml")).read_text())
                self.assertEqual((cfg["name"], roles.model_pair(cfg)), (name, pair))

    def test_dispatch_requires_catalog_and_explicit_upgrade(self):
        cfg = {"name": "dev_f", "model": "gpt-6-luna", "model_reasoning_effort": "low"}
        ticket = {"role": "dev_f"}
        catalog = {"models": [{"slug": model, "supported_reasoning_levels": [{"effort": level}]}
                              for model, level in (roles.PARENT, ("gpt-6-luna", "low"), ("gpt-6.1-terra", "medium"))]}
        with patch.object(roles.subprocess, "run") as cli:
            cli.return_value.stdout = json.dumps(catalog)
            request = {"model": "gpt-6.1-terra", "effort": "medium", "reason": "复杂度提高"}
            self.assertEqual(roles.select_model(dict(ticket, modelOverride=request), cfg)["selected"],
                             ("gpt-6.1-terra", "medium"))
            self.assertEqual(roles.select_model(ticket, cfg)["selected"], ("gpt-6-luna", "low"))
            for change in ({"reason": " "}, {"effort": "high"}, {"model": "unknown"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    roles.select_model(dict(ticket, modelOverride=request | change), cfg)
            for role in ("independent_eval", "eval_subject"):
                with self.subTest(role=role), self.assertRaises(ValueError):
                    roles.select_model({"role": role, "modelOverride": request},
                                       {"name": role, "model": roles.EVAL[0], "model_reasoning_effort": roles.EVAL[1]})

    def test_observed_route_is_bound_to_both_threads(self):
        selection = {"parent": list(roles.PARENT), "selected": ["gpt-6-luna", "low"]}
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
