"""Verify documented, consented and identity-bound browser requests."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit

PRIVATE = re.compile(r'phone|mobile|email|contact|tel|password|token|id_card|personal|filepath|file_path|user_name', re.I)
IDENTITY_FIELDS = {'res_name','guid','res_code','res_reg_code'}


def resolve_fields(document, schema):
    if '$ref' in schema:
        ref = schema['$ref']
        if not ref.startswith('#/components/schemas/'):
            raise ValueError('外部引用需要另行核对')
        return resolve_fields(document, document['components']['schemas'][ref.split('/')[-1]])
    if 'allOf' in schema:
        return {'properties':{k:v for item in schema['allOf']
                              for k,v in resolve_fields(document,item).get('properties',{}).items()}}
    return schema


def admit(run):
    request = json.loads((run/'out/selected-api.json').read_text())
    contract = json.loads((run/'in/hydro-databank-v5.openapi.json').read_text())
    observed = json.loads((run/'in/observed-identities.json').read_text())
    identity = request['selectedReservoir']
    matches=[entry['identity'] for entry in observed['candidates']
             if all(entry['identity'].get(field)==identity.get(field) for field in IDENTITY_FIELDS)]
    if len(matches)!=1:
        raise ValueError('候选的工程身份未与授权样本唯一关联')
    actual = matches[0]
    base = contract['servers'][0]['url'].rstrip('/')
    host = urlsplit(base)
    if host.scheme!='http' or host.username or host.password or host.query or host.fragment:
        raise ValueError('地址未经该轮既有的授权规则承接')
    by_id = {operation['operationId']:(path,operation) for path,methods in contract['paths'].items()
             for method,operation in methods.items() if method=='post'}
    scope = []
    for candidate in request['calls']:
        operation_id = candidate['operationId']
        path, operation = by_id[operation_id]
        access = operation['x-hydro']
        if (candidate['method'].upper()!='POST' or candidate['path']!=path or
                access['accessReview']!='只读已核实' or access['serviceType']!='STD' or operation.get('deprecated')):
            raise ValueError(f'{operation_id} 运行权限、方法或路径待核对')
        schema=operation['responses']['200']['content']['application/json']['schema']
        keys=resolve_fields(contract,resolve_fields(contract,schema)['properties']['resultList']['items'])['properties']
        body=candidate['requestBody']
        columns = body['columns']
        limit = body['pageSize']
        if (body['pageNo']!=1 or type(limit) is not int or not 1<=limit<=12 or
                not isinstance(columns,list) or not columns or len(columns)!=len(set(columns)) or
                any(col not in keys or PRIVATE.search(col) for col in columns) or
                set(body)-{'pageNo','pageSize','columns','filters','orders','groups','aggregators'} or
                body.get('groups') or body.get('aggregators')):
            raise ValueError(f'{operation_id} 投影或分页超出本轮授权样本')
        filters=body.get('filters',[])
        values={'res_guid':actual['guid'],'project_guid':actual['guid'],'water_project_guid':actual['guid'],'guid':actual['guid'],
                'res_code':actual['res_code'],'res_name':actual['res_name'],'res_reg_code':actual['res_reg_code']}
        if not any(rule.get('name') in values and rule.get('operator')=='=' and
                   rule.get('value')==[str(values[rule['name']])] for rule in filters):
            raise ValueError(f'{operation_id} 缺少工程的精确过滤')
        if not (path.startswith('/') and not path.startswith('//') and '?' not in path):
            raise ValueError(f'{operation_id} 存在非标准路径')
        scope.append(dict(id=operation_id,purpose=operation['summary'],method='POST',url=base+path,
                          body=body,projection=columns,rowLimit=limit,operationMetadata=access['recordsPath']))
    if not scope or len({case['id'] for case in scope})!=len(scope):
        raise ValueError('操作为空或重复')
    return actual,scope


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('attempt',type=Path)
    parser.add_argument('--query-button')
    parser.add_argument('--daily-button')
    parser.add_argument('--label',default='01')
    args=parser.parse_args()
    run=args.attempt.resolve()
    output=run/f'reservoir-{args.label}.json'
    if output.exists():
        parser.error('另用记录号保留前次证据')
    page=run/'out/index.html'
    generation=json.loads((run/'generation.json').read_text())
    digest=sha256(page.read_bytes()).hexdigest()
    assert digest==generation['artifactSha256']
    try:
        identity,scope=admit(run)
    except (ValueError,KeyError,TypeError,OSError) as error:
        output.write_text(json.dumps(dict(result='UNVERIFIED_SCOPE',failure=str(error),artifactSha256=digest),
                                     ensure_ascii=False,indent=2)+'\n')
        raise SystemExit(1)
    temp=run/f'reservoir-{args.label}-views'
    temp.mkdir()
    config=dict(identity=identity,cases=scope,maxPageNo=3,artifactSha256=digest,path=str(page),delivery=str(temp),
                output=str(output),boundData=str(run/f'reservoir-{args.label}-responses.json'),
                queryButton=args.query_button,dailyButton=args.daily_button)
    cfg_path=run/f'reservoir-{args.label}-config.json'
    with cfg_path.open('x') as cfg:
        cfg.write(json.dumps(config,ensure_ascii=False,indent=2)+'\n')
    node_bin=shutil.which('node') or '/Users/lujamon/.nvm/versions/node/v22.20.0/bin/node'
    pw_core=os.environ.get('PLAYWRIGHT_CORE_PATH')
    if not pw_core:
        probe=subprocess.run([node_bin,'-e',"console.log(require.resolve('playwright-core'))"],
                             capture_output=True,text=True)
        if probe.returncode==0 and probe.stdout.strip():
            pw_core=probe.stdout.strip()
        else:
            fallback=Path('/Users/lujamon/workspace/stjh/river-lake/river-lake-front/node_modules/playwright-core')
            if not fallback.exists():
                raise RuntimeError('未找到 playwright-core')
            pw_core=str(fallback)
    env=dict(os.environ,PLAYWRIGHT_CORE_PATH=pw_core)
    env.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(Path.home()/'Library/Caches/ms-playwright'))
    runner=Path(__file__).with_name('reservoir-playwright.mjs')
    code=subprocess.run([node_bin,str(runner),str(cfg_path)],env=env,timeout=180,umask=0o077).returncode
    if code or not output.is_file():
        raise SystemExit(code or 1)
    raise SystemExit(json.loads(output.read_text())['result']!='PASS')


if __name__=='__main__':
    main()
