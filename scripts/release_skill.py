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
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile


REPO = Path(__file__).resolve().parents[1]
DEFAULT_SKILL_DIR = REPO / "skills" / "app-builder"
DEFAULT_OUTPUT_DIR = REPO / "dist"
DEFAULT_GITLAB_TARGET = "https://gitlab.jxstjh.com/teams/research/skill"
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


def _strip_fenced_code(text: str) -> str:
    """Return markdown lines outside fenced code blocks."""
    kept: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in text.splitlines():
        m = re.match(r"^[ \t]*(?:(?:[-+*]|\d+[.)])[ \t]+)?(`{3,}|~{3,})(.*)$", line)
        if m:
            marker = m.group(1)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not m.group(2).strip():
                fence_char, fence_len = None, 0
            continue
        if fence_char is None:
            kept.append(line)
    return "\n".join(kept)


def _validate_skill_links_and_todos(root: Path, skill_md: Path, description: str) -> None:
    """Ensure SKILL.md has no TODO placeholders, no broken local links, and links all references."""
    if "[TODO:" in description:
        raise ValueError("SKILL.md description 包含未完成的 TODO 占位符")
    text = skill_md.read_text(encoding="utf-8")
    body = re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.S)
    plain_body = _strip_fenced_code(body)
    if re.search(r"\[TODO:[^\n]*\]", plain_body):
        raise ValueError("SKILL.md 正文包含未完成的 TODO 占位符")

    linked_paths: set[str] = set()
    for match in re.finditer(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)", plain_body):
        raw_target = match.group(1).strip().strip("<>")
        if not raw_target or raw_target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        rel_part = raw_target.split("#", 1)[0]
        if not rel_part:
            continue
        target = (root / rel_part).resolve()
        if not target.is_relative_to(root) or not target.exists():
            raise ValueError(f"SKILL.md 本地链接不存在或越界: {raw_target}")
        if target.is_file():
            linked_paths.add(target.relative_to(root).as_posix())

    refs_dir = root / "references"
    if refs_dir.is_dir():
        for md_file in sorted(refs_dir.rglob("*.md")):
            rel = md_file.relative_to(root).as_posix()
            if rel not in linked_paths:
                raise ValueError(f"references/ 存在未被 SKILL.md 引用的文档: {rel}")


def validate_skill(skill_dir: Path) -> dict[str, object]:
    """Validate runtime skill structure, links, vendor hashes, and secret boundaries."""
    root = skill_dir.resolve()
    if not root.is_dir():
        raise ValueError(f"Skill 目录不存在: {root}")
    skill_md = root / "SKILL.md"
    if not skill_md.is_file():
        raise ValueError("缺少 SKILL.md")
    meta = parse_frontmatter(skill_md)
    _validate_skill_links_and_todos(root, skill_md, str(meta["description"]))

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
        "description": meta["description"],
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
        "description": validated["description"],
        "manifestFile": manifest_name,
    }


def resolve_publish_repo_url(target: str, skill_name: str) -> str:
    """Resolve a GitLab group URL, full .git URL, or local bare repo path into a pushable repo URL."""
    raw = target.strip()
    if not raw:
        raise ValueError("发布目标地址不能为空")
    if raw.startswith(("/", "./", "../", "file://")) or Path(raw).exists():
        return raw
    cleaned = raw.rstrip("/")
    if cleaned.endswith(".git"):
        return cleaned
    if re.match(r"^(?:https?|ssh)://", cleaned) or re.match(r"^[^@\s]+@[^:\s]+:", cleaned):
        return f"{cleaned}/{skill_name}.git"
    raise ValueError(f"无法识别的 Git 发布目标: {target}")


def _run_git(
    args: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 120,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise ValueError(f"git {' '.join(args)} 失败: {detail}")
    return proc


def _ensure_gitlab_project(repo_url: str, description: str) -> bool:
    """Create the target GitLab project under its group if GITLAB_TOKEN is provided."""
    token = os.environ.get("GITLAB_TOKEN", "").strip()
    if not token:
        return False
    match = re.match(r"^(https?://[^/]+)/(.+)/([^/]+?)\.git$", repo_url)
    if not match:
        return False
    base_url, group_path, project_slug = match.groups()
    headers = {"PRIVATE-TOKEN": token, "Content-Type": "application/json"}
    encoded_group = urllib.parse.quote(group_path, safe="")
    group_req = urllib.request.Request(f"{base_url}/api/v4/groups/{encoded_group}", headers=headers)
    try:
        with urllib.request.urlopen(group_req, timeout=20) as resp:
            group_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ValueError(f"查询 GitLab 分组 {group_path} 失败 (HTTP {exc.code})") from None
    except urllib.error.URLError as exc:
        raise ValueError(f"连接 GitLab 分组接口失败: {exc.reason}") from None

    namespace_id = group_data.get("id")
    if not namespace_id:
        raise ValueError(f"未获取到 GitLab 分组 ID: {group_path}")

    payload = json.dumps(
        {
            "name": project_slug,
            "path": project_slug,
            "namespace_id": namespace_id,
            "description": description,
            "visibility": "internal",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    create_req = urllib.request.Request(
        f"{base_url}/api/v4/projects",
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(create_req, timeout=20) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        if exc.code == 400 and "has already been taken" in body:
            return True
        raise ValueError(f"自动创建 GitLab 项目 {group_path}/{project_slug} 失败 (HTTP {exc.code})") from None
    except urllib.error.URLError as exc:
        raise ValueError(f"创建 GitLab 项目接口失败: {exc.reason}") from None


def _sync_staged_tree(staged_dir: Path, work_dir: Path) -> None:
    """Mirror staged_dir to work_dir root, deleting stale files while preserving .git."""
    for child in list(work_dir.iterdir()):
        if child.name == ".git":
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    for item in sorted(staged_dir.rglob("*")):
        rel = item.relative_to(staged_dir)
        target = work_dir / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item, target)
        is_exec = os.access(item, os.X_OK)
        target.chmod(0o755 if is_exec else 0o644)


def publish_to_git(
    staged_dir: Path,
    target: str,
    *,
    skill_name: str,
    version: str,
    description: str = "",
    source_commit: str | None = None,
    branch: str = "main",
    message: str | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    """Publish staged clean skill files to a dedicated Git/GitLab repository branch."""
    if not staged_dir.is_dir() or not (staged_dir / "SKILL.md").is_file():
        raise ValueError(f"待发布目录缺少 SKILL.md: {staged_dir}")
    clean_branch = branch.strip()
    if not clean_branch:
        raise ValueError("发布分支名不能为空")

    repo_url = resolve_publish_repo_url(target, skill_name)
    probe = _run_git(["ls-remote", "--heads", repo_url], timeout=30, check=False)
    if probe.returncode != 0:
        err = (probe.stderr or probe.stdout or "").strip()
        missing_repo = any(
            hint in err.lower()
            for hint in ("not found", "does not exist", "does not appear to be a git repository")
        )
        if missing_repo and not dry_run and _ensure_gitlab_project(repo_url, description):
            probe = _run_git(["ls-remote", "--heads", repo_url], timeout=30, check=False)
        if probe.returncode != 0:
            err = (probe.stderr or probe.stdout or "").strip()
            if any(hint in err.lower() for hint in ("not found", "does not exist")):
                raise ValueError(
                    f"目标仓库不存在或无访问权限: {repo_url}。"
                    "请先在对应 GitLab 分组下新建空项目（或设置 GITLAB_TOKEN 后重试）"
                )
            raise ValueError(f"探测目标仓库失败 ({repo_url}): {err}")

    head_lines = [line for line in probe.stdout.splitlines() if line.strip()]
    has_branch = any(line.endswith(f"\trefs/heads/{clean_branch}") for line in head_lines)

    with tempfile.TemporaryDirectory() as tmp:
        work_dir = Path(tmp) / "repo"
        if has_branch:
            _run_git(["clone", "--depth", "1", "--branch", clean_branch, "--single-branch", repo_url, str(work_dir)])
        elif head_lines:
            _run_git(["clone", "--depth", "1", repo_url, str(work_dir)])
            _run_git(["checkout", "-B", clean_branch], cwd=work_dir)
        else:
            _run_git(["init", "-b", clean_branch, str(work_dir)])
            _run_git(["remote", "add", "origin", repo_url], cwd=work_dir)

        _sync_staged_tree(staged_dir, work_dir)
        status_out = _run_git(["status", "--porcelain", "-uall"], cwd=work_dir).stdout
        changed_files = [line[3:] for line in status_out.splitlines() if line.strip()]
        if not changed_files:
            return {
                "status": "NO_CHANGES",
                "repoUrl": repo_url,
                "branch": clean_branch,
                "changedFiles": 0,
            }
        if dry_run:
            return {
                "status": "DRY_RUN",
                "repoUrl": repo_url,
                "branch": clean_branch,
                "changedFiles": len(changed_files),
                "files": changed_files,
            }

        user_name = _run_git(["config", "--get", "user.name"], cwd=work_dir, check=False).stdout.strip()
        user_email = _run_git(["config", "--get", "user.email"], cwd=work_dir, check=False).stdout.strip()
        if not user_name:
            _run_git(["config", "user.name", "app-builder-release"], cwd=work_dir)
        if not user_email:
            _run_git(["config", "user.email", "app-builder@local"], cwd=work_dir)

        _run_git(["add", "-A"], cwd=work_dir)
        commit_msg = (message or "").strip() or (
            f"RELEASE({skill_name}): 发布 {skill_name}@{version}"
            + (f" ({source_commit[:7]})" if source_commit else "")
        )
        _run_git(["commit", "-m", commit_msg], cwd=work_dir)
        _run_git(["push", "-u", "origin", clean_branch], cwd=work_dir)
        published_commit = _run_git(["rev-parse", "HEAD"], cwd=work_dir).stdout.strip()
        return {
            "status": "PUBLISHED",
            "repoUrl": repo_url,
            "branch": clean_branch,
            "publishedCommit": published_commit,
            "changedFiles": len(changed_files),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-dir", type=Path, default=DEFAULT_SKILL_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--version", default=None)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--publish-gitlab", nargs="?", const=DEFAULT_GITLAB_TARGET, default=None)
    parser.add_argument("--publish-branch", default="main")
    parser.add_argument("--publish-message", default=None)
    parser.add_argument("--publish-dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.check_only and args.publish_gitlab is not None:
            raise ValueError("--check-only 不能与 --publish-gitlab 同时使用")
        if args.publish_dry_run and args.publish_gitlab is None:
            raise ValueError("--publish-dry-run 须配合 --publish-gitlab 使用")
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
            if args.publish_gitlab is not None:
                payload["publish"] = publish_to_git(
                    Path(built["stagedDir"]),
                    args.publish_gitlab,
                    skill_name=str(built["name"]),
                    version=str(built["version"]),
                    description=str(built.get("description") or ""),
                    source_commit=built["gitCommit"] if isinstance(built["gitCommit"], str) else None,
                    branch=args.publish_branch,
                    message=args.publish_message,
                    dry_run=args.publish_dry_run,
                )
    except (ValueError, OSError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"release_skill: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        pub = payload.get("publish") if isinstance(payload.get("publish"), dict) else None
        pub_suffix = (
            f" -> {pub['status']}:{pub['repoUrl']}#{pub['branch']}"
            if pub
            else ""
        )
        print(
            f"{payload['status']}: {payload['name']}@{payload['version']} "
            f"({payload['fileCount']} files)"
            + (f" -> {payload['zipFile']} [{payload['zipSha256'][:12]}]" if "zipFile" in payload else "")
            + pub_suffix
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
