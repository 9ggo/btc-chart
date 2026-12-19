# 바이낸스 BTCUSDT 무기한 선물 롱숏 비율 일별 기록을 lsratio.json으로 저장(봇, 하루 네 번).
# 롱숏 비율 역발상 판단 화면(lsratio.html)용. 바이낸스 API는 최근 30일만 주므로 공개 아카이브(data.binance.vision daily metrics)로 기록을 쌓음
#  - g = 전체 계정 롱숏 비율(count_long_short_ratio), a = 상위 트레이더 계정 롱숏 비율(count_toptrader_long_short_ratio), 그날(UTC) 5분 값 평균
#  - zg·za = 그날 포함 최근 180일 평균·표준편차(표본, 90일 이상)로 본 z (edge_scan.py의 zroll(…, 180, 90)과 같음)
#  - 규칙(edge_scan.py 검증): D일 zg < −1 이면 D+1일(UTC) 롱, > +1 이면 숏, 그 사이는 쉼
import json, io, os, zipfile, datetime as dt, urllib.request, statistics
from concurrent.futures import ThreadPoolExecutor

OUT = 'lsratio.json'
BV = 'https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-{d}.zip'

def fetch(d):
    try:
        b = urllib.request.urlopen(urllib.request.Request(BV.format(d=d), headers={'User-Agent': 'btc-chart-lsratio'}), timeout=60).read()
    except Exception:
        return d, None
    z = zipfile.ZipFile(io.BytesIO(b)); g, a = [], []
    for ln in z.read(z.namelist()[0]).decode().splitlines():
        x = ln.split(',')
        if x[0].startswith('create'): continue
        try:
            if x[6]: g.append(float(x[6]))
            if x[4]: a.append(float(x[4]))
        except ValueError:
            pass
    if len(g) < 200: return d, None   # 하루 288개 중 너무 적으면 버림
    return d, {'d': d, 'g': round(sum(g) / len(g), 5), 'a': round(sum(a) / len(a), 5) if a else None, 'n': len(g)}

old = {}
if os.path.exists(OUT):
    try:
        for r in json.load(open(OUT)).get('rows', []): old[r['d']] = r
    except Exception:
        pass
today = dt.datetime.utcnow().date()
days = [(today - dt.timedelta(days=k)).isoformat() for k in range(1, 420)]
need = [d for d in days if d not in old or (old[d].get('n', 288) < 280 and d >= (today - dt.timedelta(days=4)).isoformat())]
with ThreadPoolExecutor(16) as ex:
    for d, r in ex.map(fetch, need):
        if r: old[d] = r
rows = sorted((r for d, r in old.items() if d >= days[-1]), key=lambda r: r['d'])

def z(vals, i, key):
    w = [r[key] for r in vals[max(0, i - 179):i + 1] if r.get(key) is not None]
    if len(w) < 90 or vals[i].get(key) is None: return None
    sd = statistics.stdev(w)
    return round((vals[i][key] - statistics.fmean(w)) / sd, 3) if sd > 0 else None
for i, r in enumerate(rows):
    r['zg'] = z(rows, i, 'g'); r['za'] = z(rows, i, 'a')
if len(rows) < 120: raise SystemExit(f'not enough rows: {len(rows)}')
last = rows[-1]
out = {'source': 'data.binance.vision futures/um daily metrics BTCUSDT', 'updated': dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ'),
       'rule': 'zg (global account L/S, 180d z of daily mean) < -1 -> long next UTC day, > +1 -> short, else flat',
       'latest': last, 'rows': rows}
json.dump(out, open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
print('last', last, 'rows', len(rows), 'fetched', len(need))
