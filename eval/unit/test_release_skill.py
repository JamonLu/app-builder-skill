"""Deterministic checks for skill release validation and packaging."""

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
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

    def test_rejects_broken_link_unreferenced_md_todo_and_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "app-builder"
            shutil.copytree(ROOT / "skills/app-builder", copy_dir)

            skill_md = copy_dir / "SKILL.md"
            original_md = skill_md.read_text(encoding="utf-8")

            # 1. Broken local link in SKILL.md
            skill_md.write_text(original_md + "\n见 [缺失手册](references/missing.md)\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)
            skill_md.write_text(original_md, encoding="utf-8")

            # 2. Unreferenced markdown file under references/
            stray = copy_dir / "references/stray.md"
            stray.write_text("# stray\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)
            stray.unlink()

            # 3. Unfinished TODO placeholder in SKILL.md
            skill_md.write_text(original_md + "\n[TODO: 补充说明]\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)
            skill_md.write_text(original_md, encoding="utf-8")

            # 4. Forbidden credential / private key string
            skill_md.write_text(original_md + "\n-----BEGIN PRIVATE KEY-----\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                release_skill.validate_skill(copy_dir)

    def test_resolve_publish_repo_url(self):
        self.assertEqual(
            release_skill.resolve_publish_repo_url("https://gitlab.jxstjh.com/teams/research/skill", "app-builder"),
            "https://gitlab.jxstjh.com/teams/research/skill/app-builder.git",
        )
        self.assertEqual(
            release_skill.resolve_publish_repo_url("https://gitlab.jxstjh.com/teams/research/skill/", "app-builder"),
            "https://gitlab.jxstjh.com/teams/research/skill/app-builder.git",
        )
        self.assertEqual(
            release_skill.resolve_publish_repo_url("https://gitlab.jxstjh.com/teams/research/skill/custom.git", "app-builder"),
            "https://gitlab.jxstjh.com/teams/research/skill/custom.git",
        )

    def test_publish_to_local_bare_git_repo_and_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "dist"
            built = release_skill.build_release(ROOT / "skills/app-builder", out_dir)
            staged = Path(built["stagedDir"])

            bare_repo = tmp_path / "app-builder.git"
            subprocess.run(["git", "init", "--bare", str(bare_repo)], check=True, capture_output=True)

            # 1. Dry-run should report changes without creating commits
            dry = release_skill.publish_to_git(
                staged,
                str(bare_repo),
                skill_name="app-builder",
                version=str(built["version"]),
                source_commit="abc1234",
                dry_run=True,
            )
            self.assertEqual(dry["status"], "DRY_RUN")
            self.assertEqual(dry["changedFiles"], built["fileCount"])
            refs_before = subprocess.run(
                ["git", "--git-dir", str(bare_repo), "for-each-ref"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.assertEqual(refs_before, "")

            # 2. First real publish creates main branch with clean root SKILL.md
            pub1 = release_skill.publish_to_git(
                staged,
                str(bare_repo),
                skill_name="app-builder",
                version=str(built["version"]),
                source_commit="abc1234",
            )
            self.assertEqual(pub1["status"], "PUBLISHED")
            self.assertEqual(pub1["branch"], "main")

            tree = subprocess.run(
                ["git", "--git-dir", str(bare_repo), "ls-tree", "-r", "--name-only", "refs/heads/main"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()
            self.assertIn("SKILL.md", tree)
            self.assertIn("scripts/inline-html.py", tree)
            self.assertFalse(any(name.endswith(".manifest.json") for name in tree))
            self.assertEqual(len(tree), built["fileCount"])

            # 3. Second publish with identical content is idempotent (NO_CHANGES)
            pub2 = release_skill.publish_to_git(
                staged,
                str(bare_repo),
                skill_name="app-builder",
                version=str(built["version"]),
                source_commit="abc1234",
            )
            self.assertEqual(pub2["status"], "NO_CHANGES")

            # 4. Stale extra file in target repo should be removed on next publish
            seed_work = tmp_path / "seed"
            subprocess.run(["git", "clone", str(bare_repo), str(seed_work)], check=True, capture_output=True)
            (seed_work / "stale-old-file.txt").write_text("obsolete\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(seed_work), "config", "user.name", "tester"], check=True)
            subprocess.run(["git", "-C", str(seed_work), "config", "user.email", "tester@local"], check=True)
            subprocess.run(["git", "-C", str(seed_work), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(seed_work), "commit", "-m", "add stale file"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(seed_work), "push", "origin", "main"], check=True, capture_output=True)

            pub3 = release_skill.publish_to_git(
                staged,
                str(bare_repo),
                skill_name="app-builder",
                version=str(built["version"]),
                source_commit="abc1234",
            )
            self.assertEqual(pub3["status"], "PUBLISHED")
            tree_after = subprocess.run(
                ["git", "--git-dir", str(bare_repo), "ls-tree", "-r", "--name-only", "refs/heads/main"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()
            self.assertNotIn("stale-old-file.txt", tree_after)
            self.assertEqual(len(tree_after), built["fileCount"])
