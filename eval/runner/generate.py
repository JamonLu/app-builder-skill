"""Execute one isolated, recorded API-lite generation attempt for a test case."""
import argparse
from datetime import datetime
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import time

REPO = Path(__file__).resolve().parents[2]
ROLE_FILE = REPO / 'eval/runner/role_session.py'
loader = importlib.util.spec_from_file_location('role_session', ROLE_FILE)
role = importlib.util.module_from_spec(loader)
loader.loader.exec_module(role)


def digest(path):
    with path.open('rb') as stream:
        return sha256(stream.read()).hexdigest()


def record(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def get_events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def run(case, source, attempt, requested_commit, registry, *, model=None, effort=None, skip_catalog_check=False):
    source, attempt = source.resolve(), attempt.resolve()
    spec = next(entry for entry in json.loads(registry.read_text())['cases'] if entry['id']==case)
    allowed = {entry['name']:entry['sha256'] for entry in spec['inputs']}
    for name, expected in allowed.items():
        path = source/name
        if path.parent!=source or not path.is_file() or path.is_symlink() or digest(path)!=expected:
            raise ValueError(f'用例输入和登记摘要不符：{name}')
    attempt.mkdir(mode=0o700)
    inputs = attempt / 'in'
    inputs.mkdir(mode=0o700)
    for name in allowed:
        shutil.copyfile(source/name, inputs/name)
    commit = subprocess.check_output(['git', 'rev-parse', f'{requested_commit}^{{commit}}'], cwd=REPO, text=True).strip()
    files = subprocess.check_output(
        ['git', 'ls-tree', '-r', '--name-only', commit, '--', 'skills/app-builder'],
        cwd=REPO, text=True,
    ).splitlines()
    installed = inputs / '.agents/skills/app-builder'
    for file in files:
        dest = installed / file.removeprefix('skills/app-builder/')
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(subprocess.check_output(['git', 'show', f'{commit}:{file}'], cwd=REPO))
    prompt = (inputs / 'user.txt').read_text()
    (inputs / 'user.txt').unlink()
    prompt += '\n独立执行目录中只读本次分发资料，任务产物写入 ../out。生成时禁止联网；按需求自主完成生成和可在本环境执行的自检，真实浏览器由独立验证方运行。'
    (attempt / 'prompt.txt').write_text(prompt)
    ticket = attempt / 'ticket.json'
    ticket_payload = dict(task='API-STABILITY', case=case, attempt=1, role='eval_subject',
                          read=[], write=[], worktree=None, pythonRuntime=True,
                          candidates={'API-STABILITY': commit}, expectedOutputs=['index.html'],
                          coordinatorChat='智造 Skill 持续测试与迭代优化',
                          approvalRef='负责人 2026-12-08 首轮独立完整生成测试授权')
    if model or effort:
        override = {}
        if model:
            override['model'] = model
        if effort:
            override['effort'] = effort
        ticket_payload['modelOverride'] = override
    if skip_catalog_check:
        ticket_payload['skipCatalogCheck'] = True
    record(ticket, ticket_payload)
    role.prepare(ticket)
    codex_bin = role._resolve_codex_bin()
    config_path = inputs / '.codex/config.toml'
    config_path.write_text(config_path.read_text().replace('include_instructions = false', 'include_instructions = true'))
    probe = subprocess.run(
        [codex_bin, 'sandbox', *role.cli_context(inputs), '-P', 'task-role', '--', '/bin/cat',
         str(source / 'user.txt')], cwd=inputs, env=role.environment(), capture_output=True,
    )
    assert probe.returncode and any(word in probe.stderr.lower() for word in (b'not permitted', b'denied'))
    runtime = inputs / 'runtime/bin/python3'
    ready = subprocess.run(
        [codex_bin, 'sandbox', *role.cli_context(inputs), '-P', 'task-role', '--', str(runtime), '--version'],
        cwd=inputs, env=role.environment(), capture_output=True, text=True,
    )
    if ready.returncode == 0:
        prompt += '\n本次提供的 Python 标准库运行时可通过 ./runtime/bin/python3 调用；需要检索或打包时可选用正式 Skill 的脚本。'
    (attempt / 'prompt.txt').write_text(prompt)
    cmd = [codex_bin, 'exec', '--ignore-user-config', '--ignore-rules', '--strict-config', '--json',
           '--skip-git-repo-check', *role.cli_context(inputs), '-c', 'default_permissions="task-role"', '-']
    started, clock = datetime.now().astimezone().isoformat(), time.monotonic()
    log_name = attempt / 'run.jsonl'
    with log_name.open('x') as log, (attempt / 'stderr').open('x') as errors:
        code = role.run_observed(cmd, prompt, inputs, log, errors, umask=0o077)
    ended = datetime.now().astimezone().isoformat()
    events = get_events(log_name)
    thread = next((event['thread_id'] for event in events if event['type'] == 'thread.started'), None)
    completed = next((event for event in reversed(events) if event['type'] == 'turn.completed'), None)
    routing, route_error = None, None
    try:
        if thread:
            routing = role.verify_subject_model(attempt, thread)['observed']['subject']
    except ValueError as error:
        route_error = str(error)
    out = attempt / 'out'
    artifact = out / 'index.html'
    have_artifact = artifact.is_file() and not artifact.is_symlink() and artifact.stat().st_nlink == 1
    commands = []
    for event in events:
        item = event.get('item', {})
        if event['type'] == 'item.completed' and item.get('type') == 'command_execution':
            command = item.get('command', '')
            commands.append({
                'exit': item.get('exit_code'),
                'commandSha256': sha256(command.encode()).hexdigest(),
                'resources': [file.removeprefix('skills/app-builder/') for file in files
                              if file.removeprefix('skills/app-builder/') in command and len(command) < 12000],
            })
    result = dict(case=case, skillCommit=commit, subject=thread, observedModel=routing, started=started, ended=ended,
                  elapsedSeconds=round(time.monotonic()-clock, 2), exitCode=code, routeError=route_error,
                  usage=completed.get('usage') if completed else None,
                  generationStatus=('INFRA_ERROR' if code or not completed or not routing else
                                    'ARTIFACT_CREATED' if have_artifact else 'NO_ARTIFACT'),
                  approvedInputSha256=allowed,
                  promptSha256=digest(attempt/'prompt.txt'), traceSha256=digest(log_name),
                  pythonRuntime=ready.stdout.strip() if ready.returncode == 0 else None,
                  outsideInputReadDenied=True, modelCommands=commands,
                  artifactSha256=digest(artifact) if have_artifact else None,
                  artifactBytes=artifact.stat().st_size if have_artifact else None)
    record(attempt / 'generation.json', result)
    print(json.dumps({k: result[k] for k in ['case','generationStatus','elapsedSeconds','usage','artifactSha256']}, ensure_ascii=False),flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case')
    parser.add_argument('inputs', type=Path)
    parser.add_argument('attempt', type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--registry', type=Path, default=REPO/'eval/datasets/suite.json')
    parser.add_argument('--model', default=None)
    parser.add_argument('--effort', default=None)
    parser.add_argument('--skip-catalog-check', action='store_true')
    args = parser.parse_args()
    run(
        args.case, args.inputs, args.attempt, args.commit, args.registry,
        model=args.model, effort=args.effort, skip_catalog_check=args.skip_catalog_check,
    )


if __name__ == '__main__':
    main()
