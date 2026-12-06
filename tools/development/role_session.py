"""按协调者已核准的任务单运行独立的 macOS 角色会话。"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from urllib.request import getproxies

PROJECT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text())


def prepare(ticket_file):
    if sys.platform != "darwin":
        raise RuntimeError("本配置仅在 macOS 验证")
    ticket = read(ticket_file)
    attempt = ticket_file.parent.resolve()
    inputs, outputs = attempt / "in", attempt / "out"
    outputs.mkdir(exist_ok=False)
    inputs.mkdir(exist_ok=True)
    roles = inputs / ".codex" / "agents"
    roles.mkdir(parents=True)
    (inputs / ".review-root").touch()
    name = ticket["role"]
    if name not in {"dev_a","dev_b","dev_c","dev_d","dev_e","dev_f","independent_test","independent_eval","independent_review","independent_acceptance","eval_subject"}:
        raise ValueError("未知角色")
    role = PROJECT / ".codex" / "agents" / (name + ".toml")
    cfg = tomllib.loads(role.read_text())
    if (cfg["name"], cfg["model"], cfg["model_reasoning_effort"]) != (name,"gpt-6.2-astra","high"):
        raise ValueError("专项模型配置不符")
    shutil.copyfile(role, roles / role.name)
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
    lines = ['model = "gpt-6.2-astra"', 'model_reasoning_effort = "xhigh"',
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


def run(ticket_file):
    ticket = read(ticket_file)
    attempt = ticket_file.parent.resolve()
    inputs = attempt/"in"
    cmd = [shutil.which("codex"),"exec","--ignore-user-config","--ignore-rules","--strict-config",
           "--ephemeral","--json","--skip-git-repo-check",*cli_context(inputs),"-c",'default_permissions="task-role"',"-"]
    prompt = ("你是干净的独立派单父线程 Astra/xhigh。只调度一个 "+ticket["role"]+
              " 原生专用子 Agent，fork_turns=none，沿用角色 Astra/high，禁止模型覆盖。"
              "请把原协调聊天、直接授权、任务号、尝试和下列完整任务单传给子线程，父不得代做。"
              "等待唯一子线程完成，核文件和回执，报告真实父子线程标识和待办。跨聊天不可用则原协调收取本次回执。\n"+
              json.dumps(ticket,ensure_ascii=False))
    with (attempt/"parent.jsonl").open("x") as log, (attempt/"parent.stderr").open("x") as err:
        result = subprocess.run(cmd,input=prompt,text=True,cwd=inputs,env=environment(),stdout=log,stderr=err)
    (attempt/"exit-code").write_text(str(result.returncode)+"\n")
    return result.returncode


def collect(ticket_file):
    import hashlib
    import re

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
    return {"task":ticket["task"],"role":ticket["role"],"attempt":ticket["attempt"],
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
