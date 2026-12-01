"""미국 주요 경제 일정(econ.json) 갱신.

- 이번 주 일정: Forex Factory 공개 피드(USD, 영향도 High)에서 예상치·이전치까지 받음
- 먼 일정: 연준 FOMC·BLS CPI·고용보고서 공식 발표 일정을 아래에 직접 적어 둠 (피드가 이번 주만 주기 때문)
- 지난 일정은 차트에 세로선으로 남도록 약 200일 보관
"""
import json, os, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'econ.json')
FEED = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json'

# 공식 일정 (뉴욕 시각). 출처: federalreserve.gov FOMC 캘린더, bls.gov 발표 일정
FOMC = ['2026-01-28', '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29', '2026-09-16', '2026-10-28', '2026-12-09',
        '2027-01-27', '2027-03-17', '2027-04-28', '2027-06-09', '2027-07-28', '2027-09-15', '2027-10-27', '2027-11-17']
CPI = ['2026-12-10', '2027-01-13', '2027-02-11', '2027-03-10', '2027-04-13', '2027-05-12', '2027-06-10',
       '2027-07-14', '2027-08-11', '2027-09-14', '2027-10-14', '2027-11-10', '2027-12-10']
NFP = ['2026-12-04', '2027-01-08', '2027-02-05', '2027-03-05', '2027-04-02', '2027-05-07', '2027-06-04',
       '2027-07-02', '2027-08-06', '2027-09-03', '2027-10-08', '2027-11-05', '2027-12-03']


def ms(dt):
    return int(dt.timestamp() * 1000)


def ny(day, hh, mm):
    y, m, d = map(int, day.split('-'))
    return ms(datetime(y, m, d, hh, mm, tzinfo=NY))


def static_events():
    ev = []
    for d in FOMC: ev.append({'t': ny(d, 14, 0), 'title': 'Federal Funds Rate', 'src': 'fed'})
    for d in CPI: ev.append({'t': ny(d, 8, 30), 'title': 'CPI m/m', 'src': 'bls'})
    for d in NFP: ev.append({'t': ny(d, 8, 30), 'title': 'Non-Farm Employment Change', 'src': 'bls'})
    return ev


def feed_events():
    req = urllib.request.Request(FEED, headers={'User-Agent': 'Mozilla/5.0 (btc-chart econ bot)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.load(r)
    ev = []
    for x in rows:
        if x.get('country') != 'USD' or x.get('impact') != 'High': continue
        try: t = ms(datetime.fromisoformat(x['date']))
        except Exception: continue
        e = {'t': t, 'title': x.get('title', '').strip(), 'src': 'ff'}
        if x.get('forecast'): e['fc'] = x['forecast']
        if x.get('previous'): e['prev'] = x['previous']
        ev.append(e)
    return ev


def main():
    old = []
    try:
        with open(OUT, encoding='utf-8') as f: old = json.load(f).get('events', [])
    except Exception: pass
    try: fresh = feed_events()
    except Exception as e:
        print('feed failed:', e); fresh = []
    now = ms(datetime.now(timezone.utc)); keep_from = now - 200 * 864e5
    by = {}
    # 우선순위: 공식 일정 < 예전에 받아 둔 피드 < 이번에 받은 피드 (같은 시각·같은 이름이면 뒤의 것이 덮어씀)
    for e in static_events() + old + fresh:
        if e['t'] < keep_from: continue
        k = (e['t'], e['title'])
        if k in by and by[k].get('src') == 'ff' and e.get('src') != 'ff': continue
        by[k] = e
    # 피드 주간 범위 안인데 피드에서 빠진(취소·변경) 미래 피드 일정은 지움
    if fresh:
        lo, hi = min(e['t'] for e in fresh), max(e['t'] for e in fresh)
        fk = {(e['t'], e['title']) for e in fresh}
        for k in list(by):
            e = by[k]
            if e.get('src') == 'ff' and lo <= e['t'] <= hi and e['t'] > now and k not in fk: del by[k]
    events = sorted(by.values(), key=lambda e: (e['t'], e['title']))
    out = {'source': 'Forex Factory (this week) + Federal Reserve / BLS schedules',
           'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'events': events}
    with open(OUT, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, indent=1)
    print(len(events), 'events,', len(fresh), 'from feed')


if __name__ == '__main__':
    main()
