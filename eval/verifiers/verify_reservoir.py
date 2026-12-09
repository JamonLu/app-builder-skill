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


def admit(run, basemap=None):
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
    values={'res_guid':actual['guid'],'project_guid':actual['guid'],'water_project_guid':actual['guid'],'guid':actual['guid'],
            'res_code':actual['res_code'],'res_name':actual['res_name'],'res_reg_code':actual['res_reg_code']}
    allowed_binding_keys = {'st_guid','st_code','res_guid','project_guid','water_project_guid','guid','dam_guid'}
    prepared = []
    direct_by_id = {}
    direct_by_key = {}
    for candidate in request['calls']:
        operation_id = candidate['operationId']
        path_raw = candidate.get('path', '')
        if operation_id not in by_id and basemap:
            token_url = basemap.get('tokenUrl')
            tile_prefix = basemap.get('tilePrefix', '')
            if path_raw == token_url and candidate.get('method', '').upper() == 'POST':
                continue
            if tile_prefix and path_raw.startswith(tile_prefix) and candidate.get('method', '').upper() == 'GET':
                continue
        path, operation = by_id[operation_id]
        access = operation['x-hydro']
        if (candidate['method'].upper()!='POST' or path_raw!=path or
                access['accessReview']!='只读已核实' or access['serviceType']!='STD' or operation.get('deprecated')):
            raise ValueError(f'{operation_id} 运行权限、方法或路径待核对')
        schema=operation['responses']['200']['content']['application/json']['schema']
        keys=resolve_fields(contract,resolve_fields(contract,schema)['properties']['resultList']['items'])['properties']
        body=candidate['requestBody']
        columns = body['columns']
        limit = body['pageSize']
        if (body['pageNo']!=1 or type(limit) is not int or not 1<=limit<=100 or
                not isinstance(columns,list) or not columns or len(columns)!=len(set(columns)) or
                any(col not in keys or PRIVATE.search(col) for col in columns) or
                set(body)-{'pageNo','pageSize','columns','filters','orders','groups','aggregators'} or
                body.get('groups') or body.get('aggregators')):
            raise ValueError(f'{operation_id} 投影或分页超出本轮授权样本')
        if not (path.startswith('/') and not path.startswith('//') and '?' not in path):
            raise ValueError(f'{operation_id} 存在非标准路径')
        purpose = candidate.get('purpose') or operation['summary']
        is_conditional = ('rel_dam_res' in path or 'att_dam_base' in path) and ('缺' in purpose or '补齐' in purpose)
        entry = dict(id=operation_id,purpose=operation['summary'],method='POST',url=base+path,
                     body=body,projection=columns,rowLimit=limit,operationMetadata=access['recordsPath'],
                     optional=is_conditional)
        filters=body.get('filters',[])
        has_direct = any(rule.get('name') in values and rule.get('operator')=='=' and
                         rule.get('value')==[str(values[rule['name']])] for rule in filters)
        if has_direct:
            direct_by_id[operation_id] = entry
            if isinstance(candidate.get('key'), str) and candidate['key']:
                direct_by_key[candidate['key']] = entry
        prepared.append((candidate, entry, filters, keys, has_direct))

    scope = []
    for candidate, entry, filters, keys, has_direct in prepared:
        operation_id = entry['id']
        if not has_direct:
            bindings = {}
            for field_name in ('bindings', 'runtimeBindings'):
                if isinstance(candidate.get(field_name), dict):
                    bindings.update(candidate[field_name])
            if isinstance(candidate.get('requestBodyBindings'), dict):
                for b in candidate['requestBodyBindings'].values():
                    if isinstance(b, dict) and isinstance(b.get('placeholder'), str):
                        bindings[b['placeholder']] = b
            dynamic_binding = None
            for idx, rule in enumerate(filters):
                f_name = rule.get('name')
                f_op = rule.get('operator')
                f_vals = rule.get('value')
                binding_key = None
                if isinstance(f_vals, list) and len(f_vals) == 1 and isinstance(f_vals[0], str):
                    if f_vals[0] in bindings:
                        binding_key = f_vals[0]
                    elif f'requestBody.filters[{idx}].value' in bindings:
                        binding_key = f'requestBody.filters[{idx}].value'
                if f_op in ('=', 'in') and f_name in keys and binding_key is not None:
                    b = bindings[binding_key]
                    if isinstance(b, dict):
                        src_id = b.get('sourceOperationId')
                        field_path = b.get('fieldPath') or b.get('sourceField') or ''
                        m = re.match(r'^\$\.resultList\[(?:\*|\d+)\]\.([A-Za-z0-9_]+)$', field_path)
                        src_field = m.group(1) if m else None
                        if (src_id in direct_by_id and src_field and
                                src_field in direct_by_id[src_id]['projection'] and
                                (f_name == src_field or f_name in allowed_binding_keys)):
                            dynamic_binding = {
                                'placeholder': f_vals[0],
                                'sourceOperationId': src_id,
                                'sourceField': src_field,
                                'filterName': f_name,
                                'operator': f_op,
                            }
                            break
                    elif isinstance(b, str) and f_name in allowed_binding_keys:
                        matched_src = []
                        for src_id, src_entry in direct_by_id.items():
                            for col in src_entry['projection']:
                                if (col == f_name or col in allowed_binding_keys) and (
                                    col in b or src_id in b or src_entry['purpose'] in b
                                ):
                                    matched_src.append((src_id, col))
                        if len(matched_src) > 1:
                            preferred = [
                                pair for pair in matched_src
                                if pair[1] in ('st_guid', 'st_code', 'dam_guid')
                            ]
                            if len(preferred) == 1:
                                matched_src = preferred
                        if len(matched_src) == 1:
                            dynamic_binding = {
                                'placeholder': f_vals[0],
                                'sourceOperationId': matched_src[0][0],
                                'sourceField': matched_src[0][1],
                                'filterName': f_name,
                                'operator': f_op,
                            }
                            break
                if (not dynamic_binding and f_op in ('=', 'in') and f_name in keys and
                        isinstance(f_vals, list) and len(f_vals) == 1 and isinstance(f_vals[0], str)):
                    inline_match = re.match(
                        r'^\$\{([A-Za-z0-9_]+)\.resultList\[(?:\*|\d*)\]\.([A-Za-z0-9_]+)\}$',
                        f_vals[0],
                    )
                    if inline_match:
                        ref, src_field = inline_match.group(1), inline_match.group(2)
                        src_entry = direct_by_id.get(ref) or direct_by_key.get(ref)
                        if (src_entry is not None and src_field in src_entry['projection'] and
                                (f_name == src_field or f_name in allowed_binding_keys)):
                            dynamic_binding = {
                                'placeholder': f_vals[0],
                                'sourceOperationId': src_entry['id'],
                                'sourceField': src_field,
                                'filterName': f_name,
                                'operator': f_op,
                            }
                            break
            if not dynamic_binding:
                raise ValueError(f'{operation_id} 缺少工程的精确过滤')
            if direct_by_id.get(dynamic_binding['sourceOperationId'], {}).get('optional'):
                entry['optional'] = True
            entry['dynamicBinding'] = dynamic_binding
        scope.append(entry)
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
    basemap_path = run / 'in/basemap.json'
    basemap = json.loads(basemap_path.read_text()) if basemap_path.exists() else None
    try:
        identity,scope=admit(run, basemap=basemap)
    except (ValueError,KeyError,TypeError,OSError) as error:
        output.write_text(json.dumps(dict(result='UNVERIFIED_SCOPE',failure=str(error),artifactSha256=digest),
                                     ensure_ascii=False,indent=2)+'\n')
        raise SystemExit(1)
    temp=run/f'reservoir-{args.label}-views'
    temp.mkdir()
    config=dict(identity=identity,cases=scope,maxPageNo=None,artifactSha256=digest,path=str(page),delivery=str(temp),
                output=str(output),boundData=str(run/f'reservoir-{args.label}-responses.json'),
                queryButton=args.query_button,dailyButton=args.daily_button,basemap=basemap)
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
