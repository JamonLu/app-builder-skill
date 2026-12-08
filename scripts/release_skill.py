"""Validate and package the runtime app-builder skill for distribution."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile


REPO = Path(__file__).resolve().parents[1]
DEFAULT_SKILL_DIR = REPO / "skills" / "app-builder"
DEFAULT_OUTPUT_DIR = REPO / "dist"
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
FORBIDDEN_PATTERNS = (
    re.compile(r"BEGIN (?:RSA |OPENSSH )?PRIVATE KEY"),
    re.compile(r"(?:password|passwd|api_key|secret_key)\s*[=:]\s*[\"']?[^\s\"']{4,}", re.I),
)
SKIP_NAMES = {".DS_Store", "__pycache__"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def parse_frontmatter(skill_md: Path) -> dict[str, object]:
    text = skill_md.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise ValueError("SKILL.md 缺少合法的 YAML frontmatter")
    block = match.group(1)
    name_match = re.search(r"^name:\s*(.+)$", block, re.M)
    desc_match = re.search(r"^description:\s*(.+)$", block, re.M)
    ver_match = re.search(r"^\s+version:\s*[\"']?([^\"'\n]+)[\"']?$", block, re.M)
    name = name_match.group(1).strip().strip("\"'") if name_match else ""
    description = desc_match.group(1).strip().strip("\"'") if desc_match else ""
    version = ver_match.group(1).strip() if ver_match else ""
    if not name:
        raise ValueError("SKILL.md frontmatter 缺少 name")
    if not description:
        raise ValueError("SKILL.md frontmatter 缺少 description")
    if not version:
        raise ValueError("SKILL.md frontmatter 缺少 metadata.version")
    return {"name": name, "description": description, "version": version}


def validate_skill(skill_dir: Path) -> dict[str, object]:
    """Validate runtime skill structure, hashes, hygiene, and secret boundaries."""
    root = skill_dir.resolve()
    if not root.is_dir():
        raise ValueError(f"Skill 目录不存在: {root}")
    skill_md = root / "SKILL.md"
    if not skill_md.is_file():
        raise ValueError("缺少 SKILL.md")
    meta = parse_frontmatter(skill_md)

    index_path = root / "resource-index.json"
    if not index_path.is_file():
        raise ValueError("缺少 resource-index.json")
    index_data = json.loads(index_path.read_text(encoding="utf-8"))
    resources = index_data.get("resources")
    if not isinstance(resources, list) or not resources:
        raise ValueError("resource-index.json 的 resources 不能为空")

    indexed_paths: set[str] = set()
    for entry in resources:
        rel = entry.get("path", "")
        expected_sha = entry.get("sha256", "")
        if not rel or not expected_sha:
            raise ValueError(f"resource-index.json 条目缺少 path 或 sha256: {entry}")
        target = (root / rel).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise ValueError(f"resource-index.json 引用文件不存在或越界: {rel}")
        actual_sha = file_sha256(target)
        if actual_sha != expected_sha:
            raise ValueError(f"参考资料摘要不匹配: {rel}")
        indexed_paths.add(rel)

    refs_dir = root / "references"
    if refs_dir.is_dir():
        for md_file in sorted(refs_dir.rglob("*.md")):
            rel = md_file.relative_to(root).as_posix()
            if rel not in indexed_paths:
                raise ValueError(f"references/ 存在未登记到 resource-index.json 的文档: {rel}")

    versions_path = root / "assets" / "vendor" / "versions.json"
    if versions_path.is_file():
        vendors = json.loads(versions_path.read_text(encoding="utf-8"))
        for lib, info in vendors.items():
            ver = info.get("version", "")
            files = info.get("files", {})
            lib_dir = (root / "assets" / "vendor" / f"{lib}-{ver}").resolve()
            if not lib_dir.is_dir():
                raise ValueError(f"vendor 目录缺失: {lib}-{ver}")
            for fname, expected_sha in files.items():
                target = (lib_dir / fname).resolve()
                if not target.is_relative_to(lib_dir) or not target.is_file():
                    raise ValueError(f"vendor 文件缺失: {lib}-{ver}/{fname}")
                if file_sha256(target) != expected_sha:
                    raise ValueError(f"vendor 文件摘要不匹配: {lib}-{ver}/{fname}")

    collected: list[Path] = []
    for item in sorted(root.rglob("*")):
        if any(part in SKIP_NAMES for part in item.parts) or item.suffix in SKIP_SUFFIXES:
            continue
        if item.is_symlink():
            raise ValueError(f"发布目录禁止符号链接: {item}")
        if not item.is_file():
            continue
        rel = item.relative_to(root)
        raw = item.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = ""
        if text:
            for pattern in FORBIDDEN_PATTERNS:
                if pattern.search(text):
                    raise ValueError(f"检测到禁止发布文本模式 ({pattern.pattern}): {rel}")
        collected.append(rel)

    return {
        "root": root,
        "name": meta["name"],
        "version": meta["version"],
        "files": [p.as_posix() for p in collected],
    }


def _git_commit(repo_root: Path) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or None
    except (OSError, subprocess.CalledProcessError):
        return None


def build_release(
    skill_dir: Path,
    output_dir: Path,
    version: str | None = None,
) -> dict[str, object]:
    """Validate skill_dir and write staged directory, deterministic zip, and manifest."""
    validated = validate_skill(skill_dir)
    root = Path(validated["root"])
    skill_name = str(validated["name"])
    resolved_version = (version or str(validated["version"])).strip()
    if not resolved_version or "/" in resolved_version or "\\" in resolved_version:
        raise ValueError(f"非法版本号: {resolved_version!r}")

    out_root = output_dir.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    staged_dir = out_root / skill_name
    if staged_dir.exists():
        shutil.rmtree(staged_dir)
    staged_dir.mkdir(parents=True, exist_ok=True)

    file_records: list[dict[str, object]] = []
    zip_name = f"{skill_name}-{resolved_version}.zip"
    zip_path = out_root / zip_name
    manifest_name = f"{skill_name}-{resolved_version}.manifest.json"
    manifest_path = out_root / manifest_name

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel_str in validated["files"]:
            src = root / rel_str
            dst = staged_dir / rel_str
            dst.parent.mkdir(parents=True, exist_ok=True)
            data = src.read_bytes()
            dst.write_bytes(data)
            is_exec = os.access(src, os.X_OK)
            dst.chmod(0o755 if is_exec else 0o644)

            info = zipfile.ZipInfo(f"{skill_name}/{rel_str}", date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100755 if is_exec else 0o100644) << 16
            zf.writestr(info, data)

            file_records.append(
                {
                    "path": rel_str,
                    "sha256": sha256(data).hexdigest(),
                    "bytes": len(data),
                }
            )

    manifest = {
        "name": skill_name,
        "version": resolved_version,
        "gitCommit": _git_commit(REPO),
        "fileCount": len(file_records),
        "stagedDir": str(staged_dir),
        "zipFile": zip_name,
        "zipSha256": file_sha256(zip_path),
        "zipBytes": zip_path.stat().st_size,
        "files": file_records,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        **manifest,
        "manifestFile": manifest_name,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path, default=DEFAULT_SKILL_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--version", default=None)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.check_only:
            checked = validate_skill(args.skill_dir)
            payload = {
                "status": "VALID",
                "name": checked["name"],
                "version": args.version or checked["version"],
                "fileCount": len(checked["files"]),
            }
        else:
            built = build_release(args.skill_dir, args.output_dir, args.version)
            payload = {
                "status": "RELEASE_BUILT",
                "name": built["name"],
                "version": built["version"],
                "gitCommit": built["gitCommit"],
                "fileCount": built["fileCount"],
                "zipFile": built["zipFile"],
                "zipSha256": built["zipSha256"],
                "zipBytes": built["zipBytes"],
                "manifestFile": built["manifestFile"],
            }
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"release_skill: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"{payload['status']}: {payload['name']}@{payload['version']} "
            f"({payload['fileCount']} files)"
            + (f" -> {payload['zipFile']} [{payload['zipSha256'][:12]}]" if "zipFile" in payload else "")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
