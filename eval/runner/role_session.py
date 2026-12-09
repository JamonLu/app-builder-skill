"""按协调者已核准的任务单运行独立的 macOS 角色会话。"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from urllib.request import getproxies

PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = ("gpt-6.2-sol", "high")
RESEARCH_MODEL = DEFAULT_MODEL
PARENT = EVAL = RESEARCH_MODEL
LEGACY_UNROUTED = ("gpt-6.2-astra", "high")


def _resolve_codex_bin():
    found = shutil.which("codex")
    if found:
        return found
    ext_root = Path.home() / ".vscode" / "extensions"
    if ext_root.is_dir():
        for candidate in sorted(ext_root.glob("openai.chatgpt-*/bin/*/codex"), reverse=True):
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    raise FileNotFoundError("未找到可用的 codex 可执行文件")


def read(path):
    return json.loads(path.read_text())


def model_pair(config):
    return config["model"], config["model_reasoning_effort"]


def select_model(ticket, config):
    name = ticket["role"]
    default = model_pair(config)
    if config["name"] != name or not default[0] or not default[1]:
        raise ValueError("岗位配置缺少有效角色名或默认模型")
    override = ticket.get("modelOverride")
    if override is not None:
        if not isinstance(override, dict):
            raise ValueError("modelOverride 必须为对象")
        selected = (
            str(override.get("model") or default[0]).strip(),
            str(override.get("effort") or default[1]).strip(),
        )
    else:
        selected = default
    if not selected[0] or not selected[1]:
        raise ValueError("模型名称与推理强度不能为空")
    if not ticket.get("skipCatalogCheck"):
        cli = subprocess.run([_resolve_codex_bin(), "debug", "models"], capture_output=True, text=True,
                             check=True, timeout=30)
        catalog = {item["slug"]: {level["effort"] for level in item["supported_reasoning_levels"]}
                   for item in json.loads(cli.stdout)["models"]}
        if selected[1] not in catalog.get(selected[0], set()):
            raise ValueError(f"本机 Codex 未列出 {selected[0]}/{selected[1]}")
    root_cfg_path = PROJECT / ".codex" / "config.toml"
    parent_default = model_pair(tomllib.loads(root_cfg_path.read_text())) if root_cfg_path.is_file() else default
    parent = selected if override else parent_default
    reason = ticket.get("overrideReason") or ("model_override" if override else None)
    return {"role": name, "default": default, "selected": selected, "parent": parent,
            "reason": reason}


def prepare(ticket_file):
    if sys.platform != "darwin":
        raise RuntimeError("本配置仅在 macOS 验证")
    ticket = read(ticket_file)
    attempt = ticket_file.parent.resolve()
    inputs, outputs = attempt / "in", attempt / "out"
    name = ticket["role"]
    if name not in {"dev_a","dev_b","dev_c","dev_d","dev_e","dev_f","independent_test","independent_eval","independent_review","independent_acceptance","eval_subject"}:
        raise ValueError("未知角色")
    role = PROJECT / ".codex" / "agents" / (name + ".toml")
    source = role.read_text()
    selection = select_model(ticket, tomllib.loads(source))
    model, effort = selection["selected"]
    parent_model, parent_effort = selection["parent"]
    if model_pair(tomllib.loads(source)) != (model, effort):
        source = re.sub(r'(?m)^model\s*=\s*"[^"]*"', f'model = "{model}"', source, count=1)
        source = re.sub(r'(?m)^model_reasoning_effort\s*=\s*"[^"]*"', f'model_reasoning_effort = "{effort}"', source, count=1)
    outputs.mkdir(exist_ok=False)
    inputs.mkdir(exist_ok=True)
    roles = inputs / ".codex" / "agents"
    roles.mkdir(parents=True)
    (inputs / ".review-root").touch()
    (roles / role.name).write_text(source)
    (attempt / "model-selection.json").write_text(json.dumps(selection, ensure_ascii=False) + "\n")
    (attempt / ".model-routing-v1").touch(exist_ok=False)
    permissions = {str(inputs): "read", str(outputs): "write"}
    # 只有开发角色允许写任务单指定的非 Git 元数据子目录。
    for mode in ("read","write"):
        for entry in ticket.get(mode, []):
            path = Path(entry)
            if not path.is_absolute() or path.resolve() != path or not path.exists():
                raise ValueError("路径须为已存在的规范绝对路径")
            if name.startswith("dev_"):
                checkout = Path(ticket["worktree"]).resolve()
                if path == checkout or not path.is_relative_to(checkout) or ".git" in path.parts:
                    raise ValueError("研发读写仅限受委派 checkout 内的明确子路径")
            if mode == "write":
                wt = Path(ticket["worktree"]).resolve()
                if not name.startswith("dev_") or not path.is_relative_to(wt) or path == wt or ".git" in path.parts:
                    raise ValueError("写入须限定在本开发 Worktree 的任务子路径")
            permissions[str(path)] = mode
    lines = [f'model = "{parent_model}"', f'model_reasoning_effort = "{parent_effort}"',
             'approval_policy = "never"', 'default_permissions = "task-role"',
             'web_search = "disabled"', 'project_doc_max_bytes = 0',
             '[permissions.task-role.filesystem]', '":minimal" = "read"']
    lines.extend(json.dumps(p) + " = " + json.dumps(m) for p,m in permissions.items())
    lines.extend(['[permissions.task-role.network]', 'enabled = false', '[features]',
                  'apps = false', 'plugins = false', 'hooks = false', 'memories = false',
                  'shell_snapshot = false', '[skills]', 'include_instructions = false'])
    (inputs/".codex/config.toml").write_text("\n".join(lines)+"\n")
    if ticket.get("pythonRuntime"):
        source = Path("/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9")
        runtime = inputs/"runtime"
        (runtime/"bin").mkdir(parents=True)
        shutil.copy2(source/"bin/python3.9",runtime/"bin/python3")
        shutil.copyfile(source/"Python3",runtime/"Python3")
        shutil.copytree(source/"Resources",runtime/"Resources",symlinks=True)
        shutil.copytree(source/"lib/python3.9",runtime/"lib/python3.9",ignore=shutil.ignore_patterns(
            "site-packages","__pycache__","test","tests","idlelib","tkinter","ensurepip","*.pyc","config-*"))
    (inputs/"task.json").write_text(json.dumps(ticket,ensure_ascii=False,indent=2)+"\n")


def environment():
    env = {k: os.environ[k] for k in ("HOME","USER","PATH","LANG","TMPDIR","SHELL") if k in os.environ}
    proxies = getproxies()
    env.update(HTTP_PROXY=proxies.get("http",""), HTTPS_PROXY=proxies.get("https",""), NO_PROXY="127.0.0.1,localhost")
    return env


def cli_context(directory):
    return ["-C", str(directory), "-c", 'project_root_markers=[".review-root"]',
            "-c", "projects={"+json.dumps(str(directory))+'={trust_level="trusted"}}']


def uses_routing(attempt, role):
    if (attempt / "model-selection.json").is_file():
        return True
    cfg = attempt / "in/.codex"
    if ((attempt / ".model-routing-v1").is_file() or "# model-routing-v1" in (cfg / "config.toml").read_text() or
            model_pair(tomllib.loads((cfg / "agents" / (role + ".toml")).read_text())) != LEGACY_UNROUTED):
        raise ValueError("缺少本次派单的模型快照")
    return False


def run(ticket_file):
    ticket = read(ticket_file)
    attempt = ticket_file.parent.resolve()
    inputs = attempt/"in"
    cmd = [_resolve_codex_bin(),"exec","--ignore-user-config","--ignore-rules","--strict-config",
           "--ephemeral","--json","--skip-git-repo-check",*cli_context(inputs),"-c",'default_permissions="task-role"',"-"]
    role = tomllib.loads((inputs / ".codex/agents" / (ticket["role"] + ".toml")).read_text())
    model, effort = model_pair(role)
    parent_model, parent_effort = model_pair(tomllib.loads((inputs / ".codex/config.toml").read_text()))
    prompt = (f"你是干净的独立派单父线程 {parent_model}/{parent_effort}。只调度一个 "+ticket["role"]+
              f" 原生专用子 Agent，fork_turns=none，使用该角色的 {model}/{effort}，禁止模型覆盖、替换角色或回退。"
              "请把原协调聊天、直接授权、任务号、尝试和下列完整任务单传给子线程，父不得代做。"
              "等待唯一子线程完成，核文件和回执，报告真实父子线程标识和待办。跨聊天不可用则原协调收取本次回执。\n"+
              json.dumps(ticket,ensure_ascii=False))
    selection = attempt / "model-selection.json"
    with (attempt/"parent.jsonl").open("x") as log, (attempt/"parent.stderr").open("x") as err:
        if uses_routing(attempt, ticket["role"]):
            expected = read(selection)
            if (list((model, effort)) != expected["selected"] or
                    list(model_pair(tomllib.loads((inputs / ".codex/config.toml").read_text()))) != expected["parent"]):
                raise ValueError("已签发的派单配置发生变化")
            code = run_observed(cmd, prompt, inputs, log, err)
        else:
            code = subprocess.run(cmd,input=prompt,text=True,cwd=inputs,env=environment(),stdout=log,stderr=err).returncode
    (attempt/"exit-code").write_text(str(code)+"\n")
    return code


def run_observed(cmd, prompt, inputs, log, err, *, umask=-1):
    # CLI 的临时会话也会发出本地运行事件。只保留路由字段，原始任务和样本不进入模型记录。
    seen = set()
    env = dict(environment(), RUST_LOG="warn,codex_otel.trace_safe=info")
    with tempfile.TemporaryFile(mode="w+") as source, (inputs.parent / "model-events.jsonl").open("x") as routes:
        source.write(prompt)
        source.seek(0)
        with subprocess.Popen(cmd, stdin=source, stdout=log, stderr=subprocess.PIPE, text=True,
                              cwd=inputs, env=env, umask=umask) as process:
            for line in process.stderr:
                if " INFO codex_otel.trace_safe: " not in line:
                    err.write(line)
                    continue
                fields = dict(re.findall(r'(?:^| )([\w.]+)=("[^"]*"|[^\s]+)', line))
                kind = fields.get("event.name", "").strip('"')
                if kind not in {"codex.conversation_starts", "codex.websocket_request", "codex.api_request", "codex.sse_event"}:
                    continue
                row = tuple(fields.get(k, "").strip('"') for k in ("conversation.id", "model", "slug", "reasoning_effort"))
                key = (kind, *row)
                if row[0] and key not in seen:
                    seen.add(key)
                    routes.write(json.dumps(key) + "\n")
                    routes.flush()
            return process.wait()


def verify_route(attempt, expected_threads):
    events = [json.loads(line) for line in (attempt / "model-events.jsonl").read_text().splitlines()]
    if {thread for _, thread, *_ in events} != {thread for thread, _ in expected_threads.values()}:
        raise ValueError("Codex 实际线程与指定的受限会话不符")
    actual = {}
    for label, (thread, expected) in expected_threads.items():
        observed = [row for row in events if row[1] == thread]
        starts = {(model, effort) for kind, _, model, _, effort in observed if kind == "codex.conversation_starts"}
        replies = [row for row in observed if row[0] == "codex.sse_event"]
        if (starts != {tuple(expected)} or not replies
                or any(model != expected[0] or slug != expected[0] for _, _, model, slug, _ in observed)):
            raise ValueError(f"{label} 运行模型、推理等级或响应记录与派单不符")
        actual[label] = list(starts.pop())
    return actual


def verify_models(attempt, parent, child):
    selected = read(attempt / "model-selection.json")
    actual = verify_route(attempt, {"parent": (parent, selected["parent"]),
                                    "child": (child, selected["selected"])})
    return dict(selected, observed=actual)


def verify_subject_model(attempt, subject):
    selected = read(attempt / "model-selection.json")
    actual = verify_route(attempt, {"subject": (subject, selected["selected"])})
    return dict(selected, observed=actual)


def collect(ticket_file):
    import hashlib

    ticket = read(ticket_file)
    attempt = ticket_file.parent
    if (attempt/"exit-code").read_text().strip() != "0":
        raise ValueError("角色进程未成功收件")
    events = [json.loads(line) for line in (attempt/"parent.jsonl").read_text().splitlines()]
    parent = next(e["thread_id"] for e in events if e["type"]=="thread.started")
    result = read(attempt/"out/receipt.json")
    if any(result[k] != ticket[k] for k in ("role","task","attempt","candidates")):
        raise ValueError("岗位、尝试或候选与派单不符")
    child = result["child"]
    if (child==parent or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",child)
            or not any(child in str(e["item"].get("text","")) for e in events if e.get("item",{}).get("type")=="agent_message")):
        raise ValueError("独立父子标识与执行回执不符")
    if result["result"] not in {"PASS","FAIL"} or not result.get("evidence"):
        raise ValueError("缺少实际交付结论或证据")
    hashes = {}
    for filename in ticket["expectedOutputs"]:
        if Path(filename).name!=filename:
            raise ValueError("交付名须为单个文件名")
        path = attempt/"out"/filename
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1:
            raise ValueError("缺交付或交付类型不符")
        hashes[filename]=hashlib.sha256(path.read_bytes()).hexdigest()
    routing = {}
    if uses_routing(attempt, ticket["role"]):
        for event in events:
            if (event.get("type") in {"model_reroute", "model.rerouted"} or event.get("method") == "model/rerouted"
                    or (event.get("type") == "warning" and "rerout" in str(event.get("message", "")).lower())):
                raise ValueError("Codex 已报告模型重路由，请核查本次派单")
        routing["modelRouting"] = verify_models(attempt, parent, child)
    return {**routing,"task":ticket["task"],"role":ticket["role"],"attempt":ticket["attempt"],
            "parent":parent,"child":child,"candidates":ticket["candidates"],"result":result["result"],
            "artifacts":hashes,"logSha256":hashlib.sha256((attempt/"parent.jsonl").read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action",choices=["prepare","run","collect"])
    parser.add_argument("ticket",type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.ticket)
    elif args.action == "collect":
        print(json.dumps(collect(args.ticket),ensure_ascii=False))
    else:
        sys.exit(run(args.ticket))
