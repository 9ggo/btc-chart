"""미국 주요 경제 일정(econ.json) 갱신.

- 이번 주 일정: Forex Factory 공개 피드(USD, 영향도 High)에서 예상치·이전치까지 받음
- 먼 일정: 연준 FOMC·BLS CPI·고용보고서 공식 발표 일정을 아래에 직접 적어 둠 (피드가 이번 주만 주기 때문)
- 발표된 실제 값: 고용보고서·CPI·PPI는 BLS 공식 API, 기준금리·소매판매·실업수당 청구·JOLTS·근원 PCE·GDP 속보치는
  FRED(세인트루이스 연은, 키 없는 CSV)에서 받아 'act'로 저장 (피드에 실제 값이 없음). ISM·미시간대 심리 등 무료 공식 자료가 없는 건 빈칸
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


# 발표된 실제 값: Forex Factory 피드에는 실제 값이 없어서 BLS 공식 API(키 없이 하루 25번)에서 받음
BLS_API = 'https://api.bls.gov/publicAPI/v2/timeseries/data/'
# 일정 이름 → (BLS 시리즈, 계산 방식)
BLS_MAP = [
    ('Non-Farm Employment Change', 'CES0000000001', 'chgK'),
    ('Unemployment Rate', 'LNS14000000', 'lvl'),
    ('Average Hourly Earnings m/m', 'CES0500000003', 'mom'),
    ('Core CPI m/m', 'CUSR0000SA0L1E', 'mom'),
    ('CPI m/m', 'CUSR0000SA0', 'mom'),
    ('CPI y/y', 'CUUR0000SA0', 'yoy'),
    ('Core CPI y/y', 'CUUR0000SA0L1E', 'yoy'),
    ('PPI m/m', 'WPSFD4', 'mom'),
    ('Core PPI m/m', 'WPSFD49104', 'mom'),
]


def bls_actuals(events, now):
    """발표 시각이 지났고 실제 값이 없는 최근 3일 일정만 골라 BLS에서 채움"""
    want = [e for e in events if e['t'] <= now and e['t'] > now - 3 * 864e5 and not e.get('act')
            and any(e['title'] == m[0] for m in BLS_MAP)]
    if not want: return 0
    sids = sorted({m[1] for m in BLS_MAP for e in want if e['title'] == m[0]})
    y = datetime.now(timezone.utc).year
    body = json.dumps({'seriesid': sids, 'startyear': str(y - 1), 'endyear': str(y)}).encode()
    req = urllib.request.Request(BLS_API, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'btc-chart econ bot'})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    ser = {}
    for sr in (res.get('Results') or {}).get('series', []):
        pts = {}
        for d in sr.get('data', []):
            if not d.get('period', '').startswith('M') or d['period'] == 'M13': continue
            try: pts[(int(d['year']), int(d['period'][1:]))] = float(d['value'])
            except Exception: pass
        ser[sr['seriesID']] = pts
    n = 0
    for e in want:
        sid, how = next((m[1], m[2]) for m in BLS_MAP if m[0] == e['title'])
        pts = ser.get(sid) or {}
        rel = datetime.fromtimestamp(e['t'] / 1000, NY)
        ym = (rel.year, rel.month - 1) if rel.month > 1 else (rel.year - 1, 12)   # 발표 달의 전달 자료여야 함 (아직 안 올라왔으면 건너뜀)
        pm = (ym[0], ym[1] - 1) if ym[1] > 1 else (ym[0] - 1, 12)
        cur, prv, ly = pts.get(ym), pts.get(pm), pts.get((ym[0] - 1, ym[1]))
        if cur is None: continue
        if how == 'lvl': v = f'{cur:.1f}%'
        elif how == 'chgK' and prv is not None: v = f'{round(cur - prv)}K'
        elif how == 'mom' and prv: v = f'{(cur / prv - 1) * 100:.1f}%'
        elif how == 'yoy' and ly: v = f'{(cur / ly - 1) * 100:.1f}%'
        else: continue
        e['act'] = v; n += 1
    return n


# FRED 공개 CSV(키 없음). 일정 이름 → (시리즈, 계산 방식, 자료 기준)
#   기준: m1 = 발표 달의 전달 월간 자료, m2 = 두 달 전, wk = 발표일(목) 5일 전 토요일로 끝난 주, q = 직전 분기, fed = 결정 다음 날부터 적용된 목표 상단
FRED_CSV = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}'
FRED_MAP = [
    ('Federal Funds Rate', 'DFEDTARU', 'rate', 'fed'),
    ('Retail Sales m/m', 'RSAFS', 'mom', 'm1'),
    ('Core Retail Sales m/m', 'RSFSXMV', 'mom', 'm1'),
    ('Unemployment Claims', 'ICSA', 'K', 'wk'),
    ('JOLTS Job Openings', 'JTSJOL', 'M', 'm2'),
    ('Core PCE Price Index m/m', 'PCEPILFE', 'mom', 'm1'),
    ('Core PCE Price Index y/y', 'PCEPILFE', 'yoy', 'm1'),
    ('Advance GDP q/q', 'A191RL1Q225SBEA', 'lvl1', 'q'),   # 속보치만 (잠정·확정치는 FRED에 이전 추정치가 이미 있어 발표 전 값이 들어갈 수 있음)
]


def fred_series(sid, start):
    req = urllib.request.Request(FRED_CSV.format(sid=sid, start=start), headers={'User-Agent': 'Mozilla/5.0 (btc-chart econ bot)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = r.read().decode('utf-8', 'replace').strip().splitlines()[1:]
    pts = {}
    for ln in rows:
        d, _, v = ln.partition(',')
        try: pts[d.strip()] = float(v)
        except ValueError: pass   # 빈 값('.')
    return pts


def fred_actuals(events, now):
    """발표 시각이 지났고 실제 값이 없는 최근 3일 일정만 골라 FRED에서 채움 (해당 기간 자료가 아직 없으면 다음 실행 때 다시)"""
    want = [e for e in events if e['t'] <= now and e['t'] > now - 3 * 864e5 and not e.get('act')
            and any(e['title'] == m[0] for m in FRED_MAP)]
    if not want: return 0
    start = (datetime.now(timezone.utc) - timedelta(days=800)).strftime('%Y-%m-%d')
    cache, n = {}, 0
    for e in want:
        sid, how, base = next(m[1:] for m in FRED_MAP if m[0] == e['title'])
        if sid not in cache:
            try: cache[sid] = fred_series(sid, start)
            except Exception as ex: print('FRED', sid, 'failed:', ex); cache[sid] = {}
            print('FRED', sid, len(cache[sid]), 'points, last', max(cache[sid]) if cache[sid] else '-')
        pts = cache[sid]
        rel = datetime.fromtimestamp(e['t'] / 1000, NY).date()
        mkey = lambda y, m: f'{y:04d}-{m:02d}-01'
        def back(y, m, k):
            m -= k
            while m < 1: m += 12; y -= 1
            return y, m
        v = None
        if base == 'fed':   # 결정은 다음 날부터 적용 → 결정일 다음 날 이후 첫 값
            for k in range(1, 5):
                d = (rel + timedelta(days=k)).isoformat()
                if d in pts: v = f'{pts[d]:.2f}%'; break
        elif base == 'wk':
            cur = pts.get((rel - timedelta(days=5)).isoformat())
            if cur is not None: v = f'{round(cur / 1000)}K'
        elif base == 'q':
            qy, qm = back(rel.year, (rel.month - 1) // 3 * 3 + 1, 3)   # 속보치는 분기 끝난 다음 달 말 → 발표일이 든 분기의 바로 앞 분기
            cur = pts.get(mkey(qy, qm))
            if cur is not None: v = f'{cur:.1f}%'
        else:
            y, m = back(rel.year, rel.month, 1 if base == 'm1' else 2)
            cur, prv, ly = pts.get(mkey(y, m)), pts.get(mkey(*back(y, m, 1))), pts.get(mkey(y - 1, m))
            if cur is None: pass
            elif how == 'mom' and prv: v = f'{(cur / prv - 1) * 100:.1f}%'
            elif how == 'yoy' and ly: v = f'{(cur / ly - 1) * 100:.1f}%'
            elif how == 'M': v = f'{cur / 1000:.2f}M'
        if v: e['act'] = v; n += 1
    return n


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
    acts = {(e['t'], e['title']): e['act'] for e in old if e.get('act')}   # 이미 받아 둔 실제 값은 피드가 덮어도 유지
    for e in static_events() + old + fresh:
        if e['t'] < keep_from: continue
        k = (e['t'], e['title'])
        if k in by and by[k].get('src') == 'ff' and e.get('src') != 'ff': continue
        by[k] = dict(e, act=acts[k]) if k in acts else e
    # 피드 주간 범위 안인데 피드에서 빠진(취소·변경) 미래 피드 일정은 지움
    if fresh:
        lo, hi = min(e['t'] for e in fresh), max(e['t'] for e in fresh)
        fk = {(e['t'], e['title']) for e in fresh}
        for k in list(by):
            e = by[k]
            if e.get('src') == 'ff' and lo <= e['t'] <= hi and e['t'] > now and k not in fk: del by[k]
    events = sorted(by.values(), key=lambda e: (e['t'], e['title']))
    try: print(bls_actuals(events, now), 'actuals from BLS')
    except Exception as e: print('BLS failed:', e)
    try: print(fred_actuals(events, now), 'actuals from FRED')
    except Exception as e: print('FRED failed:', e)
    out = {'source': 'Forex Factory (this week) + Federal Reserve / BLS schedules, actuals from BLS API and FRED',
           'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'events': events}
    with open(OUT, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, indent=1)
    print(len(events), 'events,', len(fresh), 'from feed')


def next_wait():
    """--next: 발표를 기다리는 실행(econ.yml 'watch')이 다음에 몇 초 쉴지. 끝났으면 'done'
    GitHub 예약 실행은 '10분마다'라고 써도 실제로는 한 시간 가까이 밀려서(12/10 CPI: 13:30 발표 → 14:38 실행),
    발표 전에 한 번 띄운 실행이 발표 시각까지 기다렸다가 받아질 때까지 짧게 다시 받음.
    BLS 키 없는 API는 하루 25번 한도라 발표 직후 20분은 2분, 그 뒤 90분까지는 10분 간격"""
    with open(OUT, encoding='utf-8') as f: events = json.load(f).get('events', [])
    now = ms(datetime.now(timezone.utc))
    titles = {m[0] for m in BLS_MAP} | {m[0] for m in FRED_MAP if m[3] != 'fed'}   # 기준금리는 FRED에 다음 날 올라와 제외
    todo = [e['t'] for e in events if e['title'] in titles and not e.get('act')]
    late = [t for t in todo if now - 90 * 6e4 < t <= now]
    if late: return 120 if now - max(late) < 20 * 6e4 else 600
    soon = [t for t in todo if now < t <= now + 5 * 36e5]
    if soon: return max(5, min(1800, int((min(soon) - now) / 1000) + 20))   # 발표 20초 뒤에 첫 시도
    return 'done'


if __name__ == '__main__':
    import sys
    if '--next' in sys.argv: print(next_wait())
    else: main()
