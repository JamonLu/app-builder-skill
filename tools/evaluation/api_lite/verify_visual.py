"""Run the offline GIS and chart regression, then verify the public test basemap."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import subprocess


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('attempt', type=Path)
    parser.add_argument('--boundary', default='loc=role:checkbox[name*="边界"]')
    parser.add_argument('--online', default='loc=role:button[name*="测试底图"]')
    parser.add_argument('--label', default='01')
    args = parser.parse_args()
    run = args.attempt.resolve()
    artifact = run/'out/index.html'
    digest = sha256(artifact.read_bytes()).hexdigest()
    assert digest == json.loads((run/'generation.json').read_text())['artifactSha256']
    prefix = f'visual-{args.label}'
    output = run/f'{prefix}.json'
    if output.exists():
        parser.error('另用记录号保留前次证据')
    config = dict(mode='basic',label='智造合成场景独立浏览器回归',boundary=args.boundary,online=args.online,
                  file=str(artifact),sha256=digest,report=str(output),desktop=str(run/f'{prefix}-desktop.png'),
                  mobile=str(run/f'{prefix}-mobile.png'),testBasemap=str(run/f'{prefix}-basemap.png'),
                  failureScreenshot=str(run/f'{prefix}-failure.png'))
    script = Path(__file__).with_name('visual-browser.js').read_text()
    js = script.replace('const input = INPUT;', 'const input = '+json.dumps(config,ensure_ascii=False)+';').encode()
    with (run/f'{prefix}.js').open('xb') as audit:
        audit.write(js)
    code = subprocess.run(['ego-browser','nodejs'],input=js,timeout=120,umask=0o077).returncode
    if code or not output.is_file():
        raise SystemExit(code or 1)
    raise SystemExit(json.loads(output.read_text())['result']!='PASS')


if __name__ == '__main__':
    main()
