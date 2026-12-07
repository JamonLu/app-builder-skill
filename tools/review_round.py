"""Coordinator checks for ZZ-V1.0-R01. No command starts a model or changes the ledger."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "docs/05-review"
ROUND = REVIEW / "round-01"
BASELINE = "ZZ-V1.0-R01"
MODEL = "gpt-6.2-astra"
SLUGS = "requirements architecture engineering implementation evaluation security consistency".split()
ROLES = {f"R{i:02}": slug for i, slug in enumerate(SLUGS, 1)}
DOC_FOLDERS = ["01-requirements", "02-technical-design", "03-implementation", "04-testing-evaluation"]
COMMON = ["baseline-manifest.json", "handoff-protocol.md", "review-rules.md",
          "schemas/review-report.schema.json", "templates/review-report-template.md"]
ID = re.compile(r"(?<![A-Za-z0-9])R0[1-7]-[0-9]{3}(?![0-9])")
REQ = re.compile(r"\b(?:FR-\d{2}\.\d{2}|(?:NFR|AC)-\d{2})\b")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def local(path):
    require(path.is_relative_to(ROOT) and path.resolve() == path, f"项目路径或符号链接异常 {path}")
    return path


def read_json(path):
    return json.loads(local(path).read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def baseline_docs():
    m = read_json(REVIEW / "baseline-manifest.json")
    require(m["baselineId"] == BASELINE, "基线编号异常")
    entries = m["documents"]
    require(len(entries) == 4, "基线应有四份方案")
    paths = []
    for i, folder in enumerate(DOC_FOLDERS, 1):
        doc = f"DOC-{i:02}"
        entry, = [e for e in entries if e["id"] == doc]
        source, = (ROOT / "docs" / folder).glob(f"{doc}-*-v1.0.md")
        require(source.relative_to(ROOT).as_posix() == entry["path"], f"{doc} 路径不一致")
        data = local(source).read_bytes()
        require((len(data), digest(data)) == (entry["bytes"], entry["sha256"]), f"{doc} 基线漂移")
        paths.append(source)
    return paths


def config(role):
    return local(ROOT / ".codex/agents" / f"{role.lower()}_{ROLES[role]}.toml")


def archived_config(path):
    relative = path.relative_to(ROOT).as_posix()
    return subprocess.check_output(["git", "-C", str(ROOT), "show", "ZZ-V1.0-R01-REV03:" + relative])


def pack_inputs(role, docs):
    stem = f"{role}-{ROLES[role]}"
    files = [*docs, *(REVIEW / f for f in COMMON), REVIEW / "roles" / f"{stem}.md"]
    if role == "R07":
        files.append(REVIEW / "templates/traceability-template.md")
    cfg = tomllib.loads(archived_config(config(role)).decode())
    require(cfg["name"] == config(role).stem and cfg["description"].startswith(role)
            and cfg["model"] == MODEL and cfg["model_reasoning_effort"] == "high"
            and f"roles/{stem}.md" in cfg["developer_instructions"], f"{role} 角色配置异常")
    members = {p.relative_to(ROOT).as_posix(): local(p).read_bytes() for p in files}
    zip_path = local(REVIEW / "packages/round-01" / f"{stem}.zip")
    checksums = read_json(zip_path.parent / "checksums.json")
    require(digest(zip_path.read_bytes()) == checksums[zip_path.name], f"{role} ZIP 原件 SHA-256 不符")
    with ZipFile(zip_path) as archive:
        names = archive.namelist()
        require(len(names) == len(members) + 1 and set(names) == set(members) | {"START.md"},
                f"{role} 输入包成员异常")
        for name, data in members.items():
            require(archive.read(name) == data, f"{role} 与源文件不一致 {name}")
        require(archive.testzip() is None, f"{role} ZIP 校验失败")
    # START.md is packaging guidance. Only canonical allowlisted files cross the boundary.
    return members


def ledger():
    state = read_json(ROUND / "state.json")
    require(state["baselineId"] == BASELINE and set(state["tasks"]) == set(ROLES), "台账角色或基线错误")
    require(digest(local(REVIEW / "baseline-manifest.json").read_bytes()) == state["manifestSha256"],
            "本轮登记的基线清单摘要不匹配")
    return state


def workspace(role):
    return local(ROOT / ".workspace/review/round-01" / role)


def attempt_name(number):
    require(type(number) is int and number > 0, "尝试号应为正整数")
    return f"attempt-{number:02d}"


def parent_config():
    path = local(ROOT / ".codex/config.toml")
    settings = tomllib.loads(archived_config(path).decode())
    require(settings.get("model") == MODEL and settings.get("model_reasoning_effort") == "xhigh",
            "总协调模型配置不符")
    return f'model = "{MODEL}"\nmodel_reasoning_effort = "xhigh"\n'


def role_runtime(target):
    # Paths must name the published attempt, not its temporary staging directory.
    return parent_config() + f'''

approval_policy = "never"
default_permissions = "review-role"
web_search = "disabled"
project_doc_max_bytes = 0

[permissions.review-role.filesystem]
":minimal" = "read"
{json.dumps(str(target / "in"), ensure_ascii=False)} = "read"
{json.dumps(str(target / "out"), ensure_ascii=False)} = "write"

[permissions.review-role.network]
enabled = false

[features]
apps = false
plugins = false
hooks = false
memories = false
shell_snapshot = false

[skills]
include_instructions = false
'''


def stage(role, docs):
    members = pack_inputs(role, docs)
    task = ledger()["tasks"][role]
    number = task["attempt"]
    require(type(number) is int and number >= 0, "台账尝试序号无效")
    # The next attempt can be prepared offline, before dispatch or any approval.
    parent = workspace(role)
    parent.mkdir(parents=True, exist_ok=True)
    target = local(parent / attempt_name(number + 1))
    require(not target.exists(), f"{target} 已存在，保留原件")
    with tempfile.TemporaryDirectory(dir=parent) as scratch:
        attempt = Path(scratch) / "attempt"
        for name, data in members.items():
            dest = attempt / "in" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        cfg_dir = attempt / "in/.codex/agents"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / config(role).name).write_bytes(archived_config(config(role)))
        (attempt / "out").mkdir()
        (attempt / "in/.review-root").touch()
        (cfg_dir.parent / "config.toml").write_text(role_runtime(target))
        attempt.rename(target)
    print(target.relative_to(ROOT))


def validate_files(folder, role, number, docs):
    from jsonschema import Draft202012Validator

    require(type(number) is int and number > 0, f"{role} 没有有效提交轮次")
    local(folder)
    names = {f"{role}-report.md", f"{role}-issues.json"}
    if role == "R07":
        names.add("R07-traceability.md")
    require({p.name for p in folder.iterdir()} == names, f"{role} 产物清单不匹配")
    files = {}
    for name in sorted(names):
        file = local(folder / name)
        require(file.is_file() and file.stat().st_nlink == 1, f"{role} 仅接收独立普通文件 {name}")
        files[name] = file.read_bytes()
    report = files[f"{role}-report.md"].decode()
    data = json.loads(files[f"{role}-issues.json"])
    validator = Draft202012Validator(read_json(REVIEW / "schemas/review-report.schema.json"))
    for error in validator.iter_errors(data):
        raise ValueError(f"{role} {error.json_path} {error.message}")
    require(data["reviewer"] == role and BASELINE in report, f"{role} 角色或报告基线错误")
    labels = {"pass": "通过", "conditional": "有条件通过", "fail": "不通过"}
    for field, value in [("评审者", role), ("结论", labels[data["conclusion"]])]:
        pattern = rf"^-\s*{field}\s*[:：]\s*(.*?)\s*$"
        require(re.findall(pattern, report, re.MULTILINE) == [value], f"{role} Markdown {field}与 JSON 不符")
    ids = [issue["issueId"] for issue in data["issues"]]
    require(all(i.startswith(role + "-") for i in ids) and len(ids) == len(set(ids))
            and set(ids) == set(ID.findall(report)), f"{role} 问题编号错误")
    if role == "R07":
        expected = set(REQ.findall(docs[0].read_text()))
        rows = re.findall(r"^\s*\|\s*([^|\n]+?)\s*\|", files["R07-traceability.md"].decode(), re.MULTILINE)
        found = [cell for cell in rows if REQ.fullmatch(cell)]
        require(set(found) == expected and len(found) == len(expected), "R07 追溯首列缺项、多项或重复")
    hashes = {name: digest(raw) for name, raw in files.items()}
    return {"role": role, "attempt": number, "digest": digest(json.dumps(hashes, sort_keys=True).encode()),
            "conclusion": data["conclusion"], "issueIds": ids, "files": hashes}


def archive_dir(role, number):
    return local(ROUND / "submissions" / role / attempt_name(number))


def check_report(role, number, docs):
    return validate_files(archive_dir(role, number), role, number, docs)


def receive(role, number, docs):
    source = local(workspace(role) / attempt_name(number) / "out")
    archive = archive_dir(role, number)
    if not source.exists():
        return check_report(role, number, docs)
    result = validate_files(source, role, number, docs)
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=archive.parent) as scratch:
            snapshot = Path(scratch) / "submission"
            snapshot.mkdir()
            for name in result["files"]:
                shutil.copyfile(local(source / name), snapshot / name)
            require(validate_files(snapshot, role, number, docs) == result, "收件过程中内容变化")
            try:
                snapshot.rename(archive)
            except OSError:
                if not archive.exists():
                    raise
    require(check_report(role, number, docs) == result, "此尝试已归档不同内容，保留原件")
    return result


def probe_roles():
    # Inspect the installed CLI's tool schema in a fresh trusted project copy, without a model turn.
    probe_root = local(ROOT / ".workspace/review")
    probe_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=probe_root) as scratch:
        tmp = Path(scratch)
        home, project = tmp / "cli", tmp / "project"
        home.mkdir()
        (project / ".codex/agents").mkdir(parents=True)
        for role in ROLES:
            path = config(role)
            (project / path.relative_to(ROOT)).write_bytes(archived_config(path))
        (project / ".codex/config.toml").write_text(parent_config())
        (home / "config.toml").write_text(f'[projects.{json.dumps(str(project))}]\ntrust_level="trusted"\n')
        env = dict(os.environ, CODEX_HOME=str(home), TMPDIR=str(tmp))
        probe = subprocess.run(["codex", "debug", "prompt-input", "EMPTY"], cwd=project, env=env,
                               capture_output=True, timeout=30)
        require(probe.returncode == 0, "CLI 无法生成离线工具描述")
        functions = []

        def collect(node):
            if isinstance(node, list):
                for item in node:
                    collect(item)
            elif isinstance(node, dict):
                if node.get("name") == "spawn_agent" and "parameters" in node:
                    functions.append(node)
                for item in node.values():
                    collect(item)

        collect(json.loads(probe.stdout))
        require(len(functions) == 1, "未发现唯一的 spawn_agent 接口")
        props = functions[0]["parameters"]["properties"]
        require("none" in props["fork_turns"]["description"], "未发现空历史选项")
        description = props["agent_type"]["description"]
        for role in ROLES:
            require(config(role).stem + ":" in description, f"CLI 未发现 {role}")
        print("本机 CLI 已列出全部七个 agent_type，支持 fork_turns=none")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("preflight")
    sub.add_parser("probe-roles")
    sub.add_parser("join")
    sub.add_parser("stage").add_argument("role", choices=ROLES)
    sub.add_parser("check").add_argument("role", choices=ROLES)
    args = parser.parse_args()
    if args.action == "probe-roles":
        probe_roles()
        return
    parent_config()
    docs = baseline_docs()
    state = ledger()
    if args.action == "stage":
        stage(args.role, docs)
        return
    for role in ROLES:
        pack_inputs(role, docs)
    if args.action == "preflight":
        from jsonschema import Draft202012Validator
        Draft202012Validator.check_schema(read_json(REVIEW / "schemas/review-report.schema.json"))
        for doc in docs:
            print(doc.name, doc.stat().st_size, digest(doc.read_bytes()))
        print("基线 4/4，角色配置与分发包 7/7，台账角色齐全")
        return
    if args.action == "check":
        result = receive(args.role, state["tasks"][args.role]["attempt"], docs)
    else:
        require(state["approvalRef"], "JOIN 关闭，尚无负责人启动授权")
        result = []
        for role, task in state["tasks"].items():
            require(task["state"] == "accepted" and all(task[k] for k in
                    ("chat", "accessCheckRef", "receiptRef", "acceptedDigest")), f"{role} 尚未验收或回执不全")
            entry = check_report(role, task["attempt"], docs)
            require(entry["digest"] == task["acceptedDigest"], f"{role} 验收后产物变化")
            result.append(entry)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ImportError, ValueError, KeyError, OSError, BadZipFile) as exc:
        sys.exit(f"核验未通过：{exc}")
