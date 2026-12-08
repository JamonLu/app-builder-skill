"""Deterministic checks for optional resource assembly."""

import base64
from hashlib import sha256
import importlib.util
from pathlib import Path
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/app-builder/scripts"


def load(stem):
    spec = importlib.util.spec_from_file_location(stem, SCRIPTS / (stem + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


inline = load("inline-html")


class VisualResources(unittest.TestCase):
    def test_optional_libraries_and_notices(self):
        source = (
            '<meta content="script-src %APP_BUILDER_SCRIPT_HASHES%">'
            '<!-- app-builder:inline vendor/echarts-6.1.0/echarts.min.js -->'
            '<!-- app-builder:inline vendor/proj4-2.23.0/proj4.js -->'
            '<!-- app-builder:inline vendor/maplibre-gl-6.21.0/maplibre-gl.mjs -->'
            '<!-- app-builder:inline vendor/maplibre-gl-6.21.0/maplibre-gl.css -->'
            '<script type="module">document.title="图表";</script>'
        )
        html = inline.assemble(source)
        parser = inline.ScriptBodies()
        parser.feed(html)
        self.assertEqual(len(parser.code), 4)
        for code in parser.code:
            digest = base64.b64encode(sha256(code.encode()).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", html)
        self.assertIn("globalThis.maplibregl=", html)
        self.assertIn("app-builder-maplibre-worker", html)
        self.assertIn("app-builder-proj4-src", html)
        self.assertIn("echarts-6.1.0/NOTICE", html)
        self.assertIn("maplibre-gl-6.21.0/LICENSE.txt", html)
        self.assertIn("proj4-2.23.0/LICENSE.md", html)
        self.assertNotIn("app-builder:inline", html)

    def test_out_of_scope_or_repeated_assets_are_rejected(self):
        outside = "<!-- app-builder:inline ../scripts/helper.js -->"
        marker = "<!-- app-builder:inline components/enterprise.css -->"
        for input_html in (outside, marker * 2):
            with self.subTest(input_html=input_html):
                with self.assertRaises(ValueError):
                    inline.assemble(input_html)

