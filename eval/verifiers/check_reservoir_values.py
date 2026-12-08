"""Compare actual browser ECharts data with the authorized response capture."""
from argparse import ArgumentParser
from datetime import date, datetime, timedelta, timezone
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
    assert browser.get('checks',{}).get('allExpectedCallsSettled') and envelope.get('live')
    by_topic={topic['purpose']:topic['rows'] for topic in envelope['live']}
    charts=envelope.get('allChartOptions') or (envelope['view']['chartOptions'] + (envelope.get('daily') or {}).get('chartOptions',[]))
    zone=timezone(timedelta(hours=8))
    clock=lambda val,tz:date.fromisoformat(val[:10]) if isinstance(val,str) else datetime.fromtimestamp(val/1000,tz).date()

    def _extract_points(chart, series):
        data=series.get('data') or []
        axes_x=chart.get('axesX') or []
        cat_x=(axes_x[0].get('data') or []) if axes_x and axes_x[0].get('type')=='category' else None
        pts=[]
        for idx,item in enumerate(data):
            if isinstance(item,dict):
                val=item.get('value')
                if isinstance(val,(list,tuple)) and len(val)>=2:
                    pts.append(dict(x=val[0],y=val[1]))
                elif val is not None and cat_x and idx<len(cat_x):
                    pts.append(dict(x=cat_x[idx],y=val))
            elif isinstance(item,(list,tuple)) and len(item)>=2:
                pts.append(dict(x=item[0],y=item[1]))
            elif item is not None and cat_x and idx<len(cat_x):
                pts.append(dict(x=cat_x[idx],y=item))
        return pts

    def rendered(*keywords, exclude=(), prefer_type=None):
        by_series=[]
        by_chart=[]
        seen_keys=set()
        for chart in charts:
            reg=chart.get('region') or ''
            lbl=chart.get('label') or ''
            if exclude and any(ex in lbl for ex in exclude):
                continue
            for s in chart.get('series',[]):
                sname=s.get('name') or ''
                stype=s.get('type') or ''
                if exclude and any(ex in sname for ex in exclude):
                    continue
                key=(stype, sname, lbl, reg)
                if key in seen_keys:
                    continue
                if any(kw in sname for kw in keywords):
                    seen_keys.add(key)
                    by_series.append((chart, s))
                elif any(kw in lbl for kw in keywords) or (any(kw in reg for kw in keywords) and not (exclude and any(ex in reg for ex in exclude))):
                    seen_keys.add(key)
                    by_chart.append((chart, s))
        matched=by_series or by_chart
        if prefer_type and any(s.get('type')==prefer_type for _,s in matched):
            matched=[(c,s) for c,s in matched if s.get('type')==prefer_type]
        if len(matched)!=1:
            raise ValueError(f'无法唯一定位图表：{keywords[0]}')
        return _extract_points(*matched[0])

    real_curve=pairs(by_topic['水库水位与库容的关系'],'stag','cap',lambda x:Decimal(str(x)))
    curve=pairs(rendered('水位库容关系','水位与库容','库容曲线','库容',exclude=('水雨情','日平均','日降雨')),'x','y',lambda x:Decimal(str(x)))
    real_daily=by_topic['水库水雨情监测日统计']
    rainfall=pairs(real_daily,'dt','day_total_rainfall',lambda x:clock(x,zone))
    displayed_rain=pairs(rendered('日总降雨量','日总雨量','日降雨量','日雨量','降雨量','日统计过程图','水库水雨情监测日统计',exclude=('库容',),prefer_type='bar'),'x','y',lambda x:clock(x,timezone.utc))
    daily_level=pairs(real_daily,'dt','day_avg_level',lambda x:clock(x,zone))
    displayed_level=pairs(rendered('日平均水位','日均水位','水情水位','日统计过程图','水库水雨情监测日统计',exclude=('库容',),prefer_type='line'),'x','y',lambda x:clock(x,timezone.utc))
    identity,=by_topic['水库基本信息']
    text=envelope['view']['text']
    has_basemap = bool((browser.get('basemap') or {}).get('tileOk', 0) > 0)
    range_ok = (('范围线' in text or '划界' in text) and
                ((browser['mapCanvases'] >= 1 and browser['basemap']['tileOk'] > 0)
                 if has_basemap else browser['mapCanvases'] == 0))
    checks=dict(
        actualIdentityMatchesPage=all(str(identity[k]) in text for k in ('res_name','guid','res_code','res_reg_code')),
        exactCurvePairs=bool(real_curve) and real_curve==curve,
        exactDailyRainfall=bool(rainfall) and rainfall==displayed_rain,
        exactDailyWaterLevel=bool(daily_level) and daily_level==displayed_level,
        rangeRegisterWithoutInventedGeometry=range_ok,
        noRawTimestampLeak=browser.get('checks',{}).get('noRawTimestampLeak',False),
        mockBoundaryAndPagination=browser.get('checks',{}).get('mockBoundaryAndPagination',False),
    )
    result=dict(result='PASS' if all(checks.values()) else 'FAIL',
                browserResult=browser.get('result'),
                desktopFitsAfterLoad=browser.get('checks',{}).get('desktopFitsAfterLoad'),
                mobileFits=browser.get('checks',{}).get('mobileFits'),
                checks=checks,additionalChecks={
        'curvePoints':len(real_curve),'rainfallDays':len(rainfall),'dailyLevelDays':len(daily_level),
        'constructionDateReturned':'comp_date' in identity,
        'pagination':browser.get('pagination'),
        'mockPaginationAndDate':browser.get('mockPaginationAndDate')})
    with (args.attempt/f'values-{args.label}.json').open('x') as output:
        output.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
