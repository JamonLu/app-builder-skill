"""Deterministic checks for optional resource assembly and OpenAPI selection."""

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
openapi = load("openapi")


class VisualResources(unittest.TestCase):
    def test_optional_libraries_and_notices(self):
        source = (
            '<meta content="script-src %APP_BUILDER_SCRIPT_HASHES%">'
            '<!-- app-builder:inline vendor/echarts-6.1.0/echarts.min.js -->'
            '<!-- app-builder:inline vendor/maplibre-gl-5.24.1/maplibre-gl.js -->'
            '<!-- app-builder:inline vendor/maplibre-gl-5.24.1/maplibre-gl.css -->'
            '<script>document.title="图表";</script>'
        )
        html = inline.assemble(source)
        parser = inline.ScriptBodies()
        parser.feed(html)
        self.assertEqual(len(parser.code), 3)
        for code in parser.code:
            digest = base64.b64encode(sha256(code.encode()).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", html)
        self.assertIn("echarts-6.1.0/NOTICE", html)
        self.assertIn("maplibre-gl-5.24.1/LICENSE.txt", html)
        self.assertNotIn("app-builder:inline", html)

    def test_out_of_scope_or_repeated_assets_are_rejected(self):
        outside = "<!-- app-builder:inline ../scripts/helper.js -->"
        marker = "<!-- app-builder:inline components/enterprise.css -->"
        for input_html in (outside, marker * 2):
            with self.subTest(input_html=input_html):
                with self.assertRaises(ValueError):
                    inline.assemble(input_html)


class OpenApiSelection(unittest.TestCase):
    def test_index_and_document_boundary(self):
        document = {
            "paths": {
                "/ok": {"post": {"operationId": "target", "summary": "工程概况",
                                 "x-hydro": {"accessReview": "只读已核实"},
                                 "responses": {"200": {"$ref": "#/components/schemas/a~1b"}}}},
                "/old": {"get": {"summary": "工程归档", "deprecated": True,
                                  "x-hydro": {"accessReview": "只读已核实"}}},
                "/catalog": {"get": {"summary": "工程候选"}},
            },
            "components": {"schemas": {"a/b": {"type": "object", "properties": {
                "remote": {"$ref": "https://example.test/schema"},
                "nested": {"$ref": "#/components/schemas/a~1b"},
            }}}},
        }
        self.assertEqual(openapi.search(document, ["工程"], False, 10)["total"], 3)
        results = openapi.search(document, ["工程"], True, 10)
        self.assertEqual([entry["path"] for entry in results["operations"]], ["/ok"])
        schemas = openapi.show(document, "target", "response")["responses"]["200"]["properties"]
        self.assertEqual(schemas["remote"]["$ref"], "https://example.test/schema")
        self.assertEqual(schemas["nested"]["$ref"], "#/components/schemas/a~1b")
