"""按协调者已核准的任务单运行独立的 macOS 角色会话。"""
import argparse
import hashlib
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action",choices=["prepare","run"])
    parser.add_argument("ticket",type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.ticket)
    else:
        sys.exit(run(args.ticket))
