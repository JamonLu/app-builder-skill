"""Deterministic checks for skill release validation and packaging."""

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("release_skill", ROOT / "scripts/release_skill.py")
release_skill = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_skill)


class ReleaseSkillTests(unittest.TestCase):
    def test_validate_real_skill_succeeds(self):
        result = release_skill.validate_skill(ROOT / "skills/app-builder")
        self.assertEqual(result["name"], "app-builder")
        self.assertIn("SKILL.md", result["files"])
        self.assertIn("scripts/inline-html.py", result["files"])
        self.assertNotIn("scripts/inspect-data.py", result["files"])

    def test_build_release_is_deterministic_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "run1"
            out2 = Path(tmp) / "run2"
            first = release_skill.build_release(ROOT / "skills/app-builder", out1)
            second = release_skill.build_release(ROOT / "skills/app-builder", out2)
            self.assertEqual(first["zipSha256"], second["zipSha256"])
            self.assertEqual(first["fileCount"], second["fileCount"])

            manifest = json.loads((out1 / first["manifestFile"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["zipSha256"], first["zipSha256"])
            zip_path = out1 / first["zipFile"]
            self.assertEqual(sha256(zip_path.read_bytes()).hexdigest(), manifest["zipSha256"])
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
            for entry in manifest["files"]:
                rel = entry["path"]
                staged = out1 / "app-builder" / rel
                self.assertEqual(sha256(staged.read_bytes()).hexdigest(), entry["sha256"])
                self.assertIn(f"app-builder/{rel}", names)

    def test_rejects_checksum_mismatch_unindexed_md_and_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "app-builder"
            shutil.copytree(ROOT / "skills/app-builder", copy_dir)

            # 1. Corrupt reference checksum
            idx_path = copy_dir / "resource-index.json"
            original_idx = idx_path.read_text(encoding="utf-8")
            corrupted = json.loads(original_idx)
            corrupted["resources"][0]["sha256"] = "0" * 64
            idx_path.write_text(json.dumps(corrupted), encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)
            idx_path.write_text(original_idx, encoding="utf-8")

            # 2. Unindexed markdown file under references/
            stray = copy_dir / "references/stray.md"
            stray.write_text("# stray\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)
            stray.unlink()

            # 3. Forbidden credential / private key string
            skill_md = copy_dir / "SKILL.md"
            original_md = skill_md.read_text(encoding="utf-8")
            skill_md.write_text(original_md + "\n-----BEGIN PRIVATE KEY-----\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)
