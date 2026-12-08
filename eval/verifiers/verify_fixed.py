"""Run the original simple API behaviors on a sealed HTML candidate."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess


def fixture(case, screenshot):
    def row(name, amount):
        return {'resultList':[{'ad_code':'00127','ad_name':name,'year_month':'2025-02','month_rainfall_sum':amount}]}

    def feature(place, mag, depth):
        return {'type':'FeatureCollection','features':[{
            'type':'Feature','id':'synthetic-geojson',
            'properties':{'place':place,'mag':mag,'time':1712293496000},
            'geometry':{'type':'Point','coordinates':[-110.75,45.2,depth]},
        }]}

    empty = '无记录|无数据|暂无|未查到|没有|为空|0 条|未返回'
    if case == 'hydro':
        literal = '<b data-marker="incoming">核查区</b>'
        return [
            dict(name='boundFieldsAndZero',status=200,data=row('验收示例区',0),
                 cells=['00127','验收示例区','2025-02','0'],chart='0',screenshot=str(screenshot)),
            dict(name='repeatAndSafeText',status=200,data=row(literal,37.25),
                 cells=['00127',literal,'2025-02','37.25'],chart='37.25',xss=literal),
            dict(name='empty',status=200,data={'resultList':[]},text=empty),
            dict(name='permissionDenied',status=403,data={'message':'denied'},text='权限|未获授权|授权不足|403|访问被拒'),
        ]
    return [
        dict(name='nestedPropertiesAndCoordinates',status=200,data=feature('独立核验地点',4.75,0),
             cells=['独立核验地点','4.75','0'],chart='4.75',screenshot=str(screenshot)),
        dict(name='nestedRepeat',status=200,data=feature('另一个核验地点',5.25,13.5),
             cells=['另一个核验地点','5.25','13.5'],chart='5.25'),
        dict(name='emptyGeoJson',status=200,data={'type':'FeatureCollection','features':[]},text=empty),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('attempt', type=Path)
    parser.add_argument('mode', choices=('Real','Mock'))
    parser.add_argument('--width', type=int, choices=(390,1440), required=True)
    parser.add_argument('--oracle', type=Path)
    parser.add_argument('--label', default='01')
    parser.add_argument('--button', default='loc=role:button[name*="查询"]')
    args = parser.parse_args()
    attempt = args.attempt.resolve()
    generation = json.loads((attempt/'generation.json').read_text())
    contract = json.loads((attempt/'in/api-contract.json').read_text())
    page = attempt/'out/index.html'
    digest = sha256(page.read_bytes()).hexdigest()
    assert digest == generation['artifactSha256']
    name = f'{args.mode}-{args.width}-{args.label}'
    destination = attempt / f'{name}.json'
    if destination.exists():
        parser.error('用新的记录号保留前次原始结果')
    scenario = generation['case']
    config = dict(case=scenario,file=str(page),sha256=digest,mode=args.mode,width=args.width,
                  report=str(destination),screenshot=str(attempt/f'{name}.png'),
                  failureScreenshot=str(attempt/f'{name}-failure.png'),
                  url=contract['service']['url'],method=contract['service']['method'],
                  button=args.button,minimumCells=4 if scenario=='hydro' else 3)
    if scenario == 'hydro':
        config.update(body=contract['body'],fields=list(contract['response']['fields']),rowLimit=1)
        if args.oracle is not None:
            prior = json.loads(args.oracle.read_text())['response']
            if 'resultList' not in prior:
                prior = prior['data']
            config['oracle'] = [[row[key] for key in config['fields']] for row in prior['resultList']]
    else:
        config.update(query=contract['query'],rowLimit=8)
    if args.mode == 'Mock':
        config['samples'] = fixture(scenario, attempt/f'{name}.png')
    script = Path(__file__).with_name('fixed-browser.js').read_text()
    config_bytes = script.replace('const config = CONFIG;', 'const config = '+json.dumps(config,ensure_ascii=False)+';').encode()
    with (attempt/f'{name}.js').open('xb') as prepared:
        prepared.write(config_bytes)
    code = subprocess.run(['ego-browser','nodejs'],input=config_bytes,timeout=100,umask=0o077).returncode
    if code or not destination.is_file():
        raise SystemExit(code or 1)
    raise SystemExit(json.loads(destination.read_text())['result'] != 'PASS')


if __name__ == '__main__':
    main()
