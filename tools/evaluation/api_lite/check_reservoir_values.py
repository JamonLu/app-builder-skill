"""Compare actual browser ECharts data with the authorized response capture."""
from argparse import ArgumentParser
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path


def pairs(rows, x, y, convert_x):
    return sorted((convert_x(row[x]),Decimal(str(row[y]))) for row in rows
                  if row.get(x) is not None and row.get(y) is not None)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('attempt',type=Path)
    parser.add_argument('--label',default='01')
    args=parser.parse_args()
    envelope=json.loads((args.attempt/f'reservoir-{args.label}-responses.json').read_text())
    browser=json.loads((args.attempt/f'reservoir-{args.label}.json').read_text())
    assert browser['result']=='PASS'
    by_topic={topic['purpose']:topic['rows'] for topic in envelope['live']}
    charts=envelope['view']['chartOptions']
    zone=timezone(timedelta(hours=8))
    clock=lambda ms,tz:datetime.fromtimestamp(ms/1000,tz).date()

    def rendered(label):
        series=[s for chart in charts if label in (chart.get('label') or '') for s in chart['series']]
        if len(series)!=1:
            raise ValueError(f'无法唯一定位图表：{label}')
        return [dict(x=item[0],y=item[1]) for item in series[0]['data']]

    real_curve=pairs(by_topic['水库水位与库容的关系'],'stag','cap',lambda x:Decimal(str(x)))
    curve=pairs(rendered('水位库容关系'),'x','y',lambda x:Decimal(str(x)))
    real_daily=by_topic['水库水雨情监测日统计']
    rainfall=pairs(real_daily,'dt','day_total_rainfall',lambda x:clock(x,zone))
    displayed_rain=pairs(rendered('日总降雨量'),'x','y',lambda x:clock(x,timezone.utc))
    daily_level=pairs(real_daily,'dt','day_avg_level',lambda x:clock(x,zone))
    displayed_level=pairs(rendered('日均水位'),'x','y',lambda x:clock(x,timezone.utc))
    identity,=by_topic['水库基本信息']
    text=envelope['view']['text']
    checks=dict(
        actualIdentityMatchesPage=all(str(identity[k]) in text for k in ('res_name','guid','res_code','res_reg_code')),
        exactCurvePairs=bool(real_curve) and real_curve==curve,
        exactDailyRainfall=bool(rainfall) and rainfall==displayed_rain,
        exactDailyWaterLevel=bool(daily_level) and daily_level==displayed_level,
        rangeRegisterWithoutInventedGeometry='范围线台账' in text and browser['mapCanvases']==0,
    )
    result=dict(result='PASS' if all(checks.values()) else 'FAIL',checks=checks,additionalChecks={
        'curvePoints':len(real_curve),'rainfallDays':len(rainfall),'dailyLevelDays':len(daily_level),
        'constructionDateReturned':'comp_date' in identity})
    with (args.attempt/f'values-{args.label}.json').open('x') as output:
        output.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
