"""Build a disclosure-safe round index from preserved attempt records."""
from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def ref(root,path):
    return {'path':str(path.relative_to(root)),'sha256':sha256(path.read_bytes()).hexdigest()}


def baseline_record(folder):
    gen=read(folder/'generation.json')
    completed=next((json.loads(line) for line in reversed((folder/'run.jsonl').read_text().splitlines())
                    if json.loads(line).get('type')=='turn.completed'),{})
    elapsed=datetime.fromisoformat(gen['generatorExited'])-datetime.fromisoformat(gen['started'])
    return dict(elapsedSeconds=round(elapsed.total_seconds(),2),usage=completed.get('usage'),
                artifactSha256=gen['artifactSha256'])


def summarize(root):
    references=read(root/'baselines.json')
    old,visual=Path(references['previousApi']),Path(references['previousVisual'])
    baselines={'hydro':old/'hydro-01','usgs':old/'usgs-01','visual-basic':visual/'basic-01',
               'reservoir-A':visual/'reservoir-A-01'}
    cases={}
    for case,previous in baselines.items():
        path=root/'attempts'/case
        g=read(path/'generation.json')
        published={key:g[key] for key in ('skillCommit','observedModel','started','ended','elapsedSeconds','usage',
                                         'generationStatus','approvedInputSha256','promptSha256','traceSha256',
                                         'artifactSha256','artifactBytes','pythonRuntime')}
        published['priorGeneration']=baseline_record(previous)
        if case=='reservoir-A':
            published['priorRepair']=baseline_record(visual/'reservoir-A-02')
        published['commands']={'count':len(g['modelCommands']),
            'nonzero':sum(entry['exit'] not in (None,0) for entry in g['modelCommands']),
            'observedResourceReferences':sorted({asset for entry in g['modelCommands'] for asset in entry['resources']})}
        published['generationEvidence']=ref(root,path/'generation.json')
        published['browser']=[]
        published['artifacts']=[]
        for result in sorted(path.glob('*.json')):
            if not result.name.startswith(('Mock-','Real-','visual-','reservoir-','values-')) or result.name.endswith('-responses.json'):
                continue
            data=read(result)
            evidence={**ref(root,result),'result':data['result']}
            for field in ('mode','checks','httpStatus','dataRows','testBasemap','responseSummary',
                          'dailyChartObserved','chartCount','additionalChecks'):
                if field in data:
                    evidence[field]=data[field]
            if isinstance(data.get('runtimeIssues'),list):
                evidence['runtimeIssueCount']=len(data['runtimeIssues'])
            if data.get('failedCheck') or data.get('failure'):
                # Protected trace owns the detailed diagnostic text.
                evidence['failureRecorded']=True
            published['browser'].append(evidence)
        artifact=path/'out/index.html'
        if artifact.is_file():
            record=ref(root,artifact)
            assert record['sha256']==g['artifactSha256']
            published['artifacts'].append(record)
        for image in sorted(path.rglob('*.png')):
            if 'in' not in image.relative_to(path).parts:
                published['artifacts'].append(ref(root,image))
        cases[case]=published
    return dict(suite='API-LITE-STABILITY-v1',scope='首轮稳定性测试',controlledEvidenceLocator='.workspace/api-lite/stability-r01-location',
                cases=cases)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('protected_round',type=Path)
    parser.add_argument('report',type=Path)
    args=parser.parse_args()
    result=summarize(args.protected_round.resolve())
    args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
