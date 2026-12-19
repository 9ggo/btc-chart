# 비트코인 반복 패턴·온체인·파생 데이터와 미래 가격의 관계 찾기 (수동, GitHub Actions 'Edge scan')
# 데이터: 바이낸스 BTCUSDT 무기한 선물 1시간봉·펀딩비·OI·롱숏 비율(data.binance.vision), Coin Metrics 무료 API 온체인, alternative.me 공포탐욕지수
# 방법: 정해 둔 후보만 시험(데이터를 보고 고르지 않음). 일 단위 = 다음 1·7·30일 로그 수익률, 시간 단위 = 다음 1시간 등.
#   - 겹치는 수익률은 Newey-West t(시차 = 기간+5), 앞 2/3 = 학습 / 뒤 1/3 = 검증, 둘 다 같은 방향인지
#   - 전체 시험 수에 Benjamini-Hochberg(FDR 10%) 보정
#   - 시간 단위 패턴은 수수료(OKX VIP2 메이커 왕복 3bp, 테이커 7.2bp)와 비교
# 온체인·공포탐욕은 하루 늦게 나온다고 보고 하루 밀어서(shift 1) 씀
import os, io, sys, json, math, zipfile, datetime as dt, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd

SYN = os.environ.get('SYNTH') == '1'
BV = 'https://data.binance.vision/data/futures/um'
UA = {'User-Agent': 'Mozilla/5.0 btc-chart-edge-scan'}
OUT = []
def say(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); OUT.append(s)

def get(url, tries=5):
    for k in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90)
            return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            err = e
        except Exception as e:
            err = e
        import time; time.sleep(2 * (k + 1))
    print('fail', url, err, flush=True); return None

def zcsv(b):
    if not b: return []
    z = zipfile.ZipFile(io.BytesIO(b)); return z.read(z.namelist()[0]).decode().splitlines()

def months(a, b):
    y, m = a; out = []
    while (y, m) <= b:
        out.append(f'{y}-{m:02d}'); m += 1
        if m > 12: y, m = y + 1, 1
    return out

TODAY = dt.date.today()
LASTM = (TODAY.replace(day=1) - dt.timedelta(days=1))
MS = months((2020, 1), (LASTM.year, LASTM.month))

# ---------------- 데이터 ----------------
def load_klines():
    def one(ym):
        rows = []
        for ln in zcsv(get(f'{BV}/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-{ym}.zip')):
            x = ln.split(',')
            try: t = int(x[0])
            except: continue
            rows.append((t, float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[7]), float(x[10])))
        return rows
    with ThreadPoolExecutor(8) as ex: R = [r for rs in ex.map(one, MS) for r in rs]
    k = pd.DataFrame(R, columns=['t', 'o', 'h', 'l', 'c', 'qv', 'tbq']).drop_duplicates('t').sort_values('t')
    k['t'] = pd.to_datetime(k.t, unit='ms', utc=True); return k.set_index('t')

def load_funding():
    def one(ym):
        rows = []
        for ln in zcsv(get(f'{BV}/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-{ym}.zip')):
            x = ln.split(',')
            try: rows.append((int(x[0]), float(x[2])))
            except: pass
        return rows
    with ThreadPoolExecutor(8) as ex: R = [r for rs in ex.map(one, MS) for r in rs]
    f = pd.DataFrame(R, columns=['t', 'r']).drop_duplicates('t').sort_values('t')
    f['t'] = pd.to_datetime(f.t, unit='ms', utc=True); return f.set_index('t').r

def load_metrics():
    days = pd.date_range('2021-12-01', TODAY - dt.timedelta(days=2), freq='D')
    def one(d):
        s = d.strftime('%Y-%m-%d'); rows = []
        for ln in zcsv(get(f'{BV}/daily/metrics/BTCUSDT/BTCUSDT-metrics-{s}.zip')):
            x = ln.split(',')
            if x[0].startswith('create'): continue
            try: rows.append((x[0], float(x[3] or 'nan'), float(x[4] or 'nan'), float(x[5] or 'nan'), float(x[6] or 'nan'), float(x[7] or 'nan')))
            except: pass
        return rows
    with ThreadPoolExecutor(24) as ex: R = [r for rs in ex.map(one, days) for r in rs]
    m = pd.DataFrame(R, columns=['t', 'oiv', 'top_acc', 'top_pos', 'glob', 'taker'])
    m['t'] = pd.to_datetime(m.t, utc=True); m = m.set_index('t').sort_index()
    return pd.DataFrame({'oiv': m.oiv.resample('1D').last(), 'top_acc': m.top_acc.resample('1D').mean(),
                         'top_pos': m.top_pos.resample('1D').mean(), 'glob': m.glob.resample('1D').mean(),
                         'taker': m.taker.resample('1D').mean()})

CMM = ['PriceUSD', 'CapMVRVCur', 'SplyExNtv', 'FlowInExNtv', 'FlowOutExNtv', 'AdrActCnt', 'TxCnt', 'HashRate', 'NVTAdj', 'FeeTotNtv', 'SplyAct1yr']
def load_cm():
    S = {}
    for mt in CMM:
        q = {'assets': 'btc', 'metrics': mt, 'frequency': '1d', 'page_size': '10000', 'start_time': '2014-01-01'}
        url = 'https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?' + urllib.parse.urlencode(q); rows = []
        try:
            while url:
                d = json.loads(get(url)); rows += d.get('data', []); url = d.get('next_page_url')
        except Exception as e:
            say(f'- Coin Metrics {mt}: 못 받음 ({e})'); continue
        s = pd.Series({pd.Timestamp(r['time'][:10], tz='UTC'): float(r[mt]) for r in rows if r.get(mt) not in (None, '')}, dtype=float)
        if len(s): S[mt] = s.sort_index()
        else: say(f'- Coin Metrics {mt}: 값 없음')
    return pd.DataFrame(S)

def load_fng():
    b = get('https://api.alternative.me/fng/?limit=0&format=json')
    if not b: return pd.Series(dtype=float)
    d = json.loads(b)['data']
    return pd.Series({pd.Timestamp(int(x['timestamp']), unit='s', tz='UTC').normalize(): float(x['value']) for x in d}).sort_index()

def synth():
    rng = np.random.default_rng(1)
    t = pd.date_range('2020-01-01', '2026-11-30 23:00', freq='1h', tz='UTC'); n = len(t)
    r = rng.standard_t(4, n) * 0.006; c = 7000 * np.exp(np.cumsum(r))
    k = pd.DataFrame({'o': np.r_[c[0], c[:-1]], 'h': c * 1.003, 'l': c * 0.997, 'c': c, 'qv': rng.lognormal(20, 0.5, n)}, index=t)
    k['tbq'] = k.qv * rng.uniform(0.4, 0.6, n)
    f = pd.Series(rng.normal(1e-4, 1e-4, n // 8), index=t[::8][:n // 8])
    dd = pd.date_range('2014-01-01', '2026-12-17', freq='D', tz='UTC'); m = len(dd)
    p = 800 * np.exp(np.cumsum(rng.normal(0.001, 0.035, m)))
    cm = pd.DataFrame({x: np.abs(np.cumsum(rng.normal(0, 1, m))) + 100 for x in CMM}, index=dd); cm['PriceUSD'] = p
    md = pd.date_range('2021-12-01', '2026-12-17', freq='D', tz='UTC')
    mt = pd.DataFrame({x: np.abs(rng.normal(1, 0.2, len(md))) for x in ['oiv', 'top_acc', 'top_pos', 'glob', 'taker']}, index=md)
    fg = pd.Series(rng.integers(5, 95, m).astype(float), index=dd)
    return k, f, mt, cm, fg

if SYN: K, F, MT, CM, FG = synth()
else:
    K = load_klines(); say(f'- 1시간봉 {len(K)}개 {K.index[0]:%Y-%m-%d} ~ {K.index[-1]:%Y-%m-%d}')
    F = load_funding(); say(f'- 펀딩비 {len(F)}개')
    MT = load_metrics(); say(f'- OI·롱숏 일별 {MT.dropna(how="all").shape[0]}일 ({MT.index[0]:%Y-%m-%d}~)')
    CM = load_cm(); say(f'- Coin Metrics {list(CM.columns)} {CM.index[0]:%Y-%m-%d} ~ {CM.index[-1]:%Y-%m-%d}')
    FG = load_fng(); say(f'- 공포탐욕 {len(FG)}일')

# ---------------- 통계 도구 ----------------
def nw_t(x, y, lag):
    """y = a + b x 의 b에 대한 Newey-West t"""
    x = np.asarray(x, float); y = np.asarray(y, float); n = len(x)
    X = np.c_[np.ones(n), x]; XtX = np.linalg.inv(X.T @ X); b = XtX @ X.T @ y; e = y - X @ b
    u = X * e[:, None]; S = u.T @ u
    for L in range(1, min(lag, n - 1) + 1):
        w = 1 - L / (lag + 1); G = u[L:].T @ u[:-L]; S += w * (G + G.T)
    V = XtX @ S @ XtX; return b[1] / math.sqrt(max(V[1, 1], 1e-300))

def pval(t):
    return math.erfc(abs(t) / math.sqrt(2))

def zroll(s, w=365, mp=180):
    m = s.rolling(w, min_periods=mp).mean(); sd = s.rolling(w, min_periods=mp).std()
    return (s - m) / sd

def prank(s, w=365, mp=180):
    return s.rolling(w, min_periods=mp).apply(lambda a: (a[:-1] < a[-1]).mean() + 0.5 * (a[:-1] == a[-1]).mean(), raw=True)

TESTS = []   # (그룹, 이름, 기간, n, t, p, 학습 IC, 검증 IC, 상하위 차이 검증, 단위)

def daily_test(name, x, px, hs=(1, 7, 30), group='일'):
    lp = np.log(px)
    for h in hs:
        fr = lp.shift(-h) - lp
        d = pd.DataFrame({'x': x, 'y': fr}).replace([np.inf, -np.inf], np.nan).dropna()
        if len(d) < 300: continue
        cut = d.index[int(len(d) * 2 / 3)]; A, B = d[d.index < cut], d[d.index >= cut]
        xs = (d.x - d.x.mean()) / d.x.std()
        t = nw_t(xs.values, d.y.values, h + 5)
        ica = A.x.rank().corr(A.y.rank()); icb = B.x.rank().corr(B.y.rank())   # 순위 상관(scipy 없이)
        q1, q4 = A.x.quantile(0.2), A.x.quantile(0.8)   # 학습 구간 기준 상·하위 20%
        sp = (B.y[B.x >= q4].mean() - B.y[B.x <= q1].mean()) * 100
        TESTS.append((group, name, f'{h}일', len(d), t, pval(t), ica, icb, sp, f'{d.index[0]:%Y-%m}'))

# ---------------- 일 단위 ----------------
kd = K.c.resample('1D').last(); qv = K.qv.resample('1D').sum(); tb = K.tbq.resample('1D').sum()
P = CM['PriceUSD'].copy() if 'PriceUSD' in CM else kd
P = P.combine_first(kd)
lp = np.log(P)
# 가격에서 나온 것(그날 종가까지 알 수 있음)
daily_test('추세: 지난 7일 수익률', lp - lp.shift(7), P, group='가격')
daily_test('추세: 지난 30일 수익률', lp - lp.shift(30), P, group='가격')
daily_test('추세: 지난 90일 수익률', lp - lp.shift(90), P, group='가격')
daily_test('200일선 위 거리(%)', P / P.rolling(200).mean() - 1, P, group='가격')
daily_test('30일 실현 변동성', (lp.diff()).rolling(30).std(), P, group='가격')
daily_test('1년 고점 대비 낙폭', P / P.rolling(365).max() - 1, P, group='가격')
# 파생(바이낸스 선물, 그날 마감까지 알 수 있음)
fd = F.resample('1D').sum()
daily_test('펀딩비 하루 합', fd, P, group='파생')
daily_test('펀딩비 7일 평균(365일 z)', zroll(fd.rolling(7).mean()), P, group='파생')
daily_test('거래대금 테이커 매수 비율 7일(z)', zroll((tb / qv).rolling(7).mean()), P, group='파생')
daily_test('거래대금 30일 변화(z)', zroll(np.log(qv.rolling(7).mean() / qv.rolling(7).mean().shift(30))), P, group='파생')
if len(MT.dropna(how='all')):
    daily_test('미결제약정 7일 변화(%)', MT.oiv / MT.oiv.shift(7) - 1, P, group='파생')
    daily_test('미결제약정 30일 변화(%)', MT.oiv / MT.oiv.shift(30) - 1, P, group='파생')
    daily_test('OI 7일 변화 − 가격 7일 변화', (MT.oiv / MT.oiv.shift(7) - 1) - (P / P.shift(7) - 1), P, group='파생')
    daily_test('상위 트레이더 롱숏(계정, 180일 z)', zroll(MT.top_acc, 180, 90), P, group='파생')
    daily_test('상위 트레이더 롱숏(포지션, 180일 z)', zroll(MT.top_pos, 180, 90), P, group='파생')
    daily_test('전체 계정 롱숏 비율(180일 z)', zroll(MT['glob'], 180, 90), P, group='파생')
    daily_test('테이커 롱숏 거래량 비율(7일, 180일 z)', zroll(MT.taker.rolling(7).mean(), 180, 90), P, group='파생')
# 온체인·심리(하루 늦게 나온다고 보고 하루 밀어서)
L1 = lambda s: s.shift(1)
if 'CapMVRVCur' in CM:
    daily_test('MVRV 수준', L1(CM.CapMVRVCur), P, group='온체인')
    daily_test('MVRV 365일 z', L1(zroll(CM.CapMVRVCur)), P, group='온체인')
if 'SplyExNtv' in CM:
    daily_test('거래소 보유량 30일 변화(365일 백분위)', L1(prank(CM.SplyExNtv / CM.SplyExNtv.shift(30) - 1)), P, group='온체인')
    daily_test('거래소 보유량 7일 변화(%)', L1(CM.SplyExNtv / CM.SplyExNtv.shift(7) - 1), P, group='온체인')
if 'FlowInExNtv' in CM and 'FlowOutExNtv' in CM:
    nf = (CM.FlowInExNtv - CM.FlowOutExNtv).rolling(7).sum()
    daily_test('거래소 순유입 7일 합(365일 z)', L1(zroll(nf)), P, group='온체인')
    daily_test('거래소 유입량 7일(365일 z)', L1(zroll(CM.FlowInExNtv.rolling(7).mean())), P, group='온체인')
if 'AdrActCnt' in CM: daily_test('활성 주소 30일 변화(z)', L1(zroll(np.log(CM.AdrActCnt.rolling(7).mean() / CM.AdrActCnt.rolling(7).mean().shift(30)))), P, group='온체인')
if 'TxCnt' in CM: daily_test('거래 건수 30일 변화(z)', L1(zroll(np.log(CM.TxCnt.rolling(7).mean() / CM.TxCnt.rolling(7).mean().shift(30)))), P, group='온체인')
if 'FeeTotNtv' in CM: daily_test('수수료 30일 변화(z)', L1(zroll(np.log(CM.FeeTotNtv.rolling(7).mean() / CM.FeeTotNtv.rolling(7).mean().shift(30)))), P, group='온체인')
if 'HashRate' in CM:
    hr = CM.HashRate
    daily_test('해시 리본(30일선/60일선 − 1)', L1(hr.rolling(30).mean() / hr.rolling(60).mean() - 1), P, group='온체인')
if 'NVTAdj' in CM: daily_test('NVT(365일 z)', L1(zroll(CM.NVTAdj.rolling(7).mean())), P, group='온체인')
if 'SplyAct1yr' in CM: daily_test('1년 안 움직인 공급 비율 30일 변화', L1(CM.SplyAct1yr / CM.SplyAct1yr.shift(30) - 1), P, group='온체인')
if len(FG): daily_test('공포탐욕지수', L1(FG), P, group='심리')

# ---------------- 시간·요일 패턴 (바이낸스 선물 1시간봉) ----------------
r1 = np.log(K.c).diff().dropna(); n = len(r1)
cutH = r1.index[int(n * 2 / 3)]
PAT = []   # (이름, n, 평균 bp, t, 학습 평균, 검증 평균, 해마다 같은 방향 수/해 수)
def pat(name, s):
    s = s.dropna()
    if len(s) < 100: return
    m = s.mean() * 1e4; t = s.mean() / (s.std() / math.sqrt(len(s)))
    a = s[s.index < cutH].mean() * 1e4; b = s[s.index >= cutH].mean() * 1e4
    yr = s.groupby(s.index.year).mean(); same = int((np.sign(yr) == np.sign(s.mean())).sum())
    PAT.append((name, len(s), m, t, a, b, f'{same}/{len(yr)}'))
for h in range(24): pat(f'UTC {h:02d}시 봉(한국 {(h + 9) % 24:02d}시)', r1[r1.index.hour == h])
rd = np.log(kd).diff().dropna()
DN = ['월', '화', '수', '목', '금', '토', '일']
cutD = rd.index[int(len(rd) * 2 / 3)]
for w in range(7):
    s = rd[rd.index.dayofweek == w]; m = s.mean() * 1e4; t = s.mean() / (s.std() / math.sqrt(len(s)))
    yr = s.groupby(s.index.year).mean(); same = int((np.sign(yr) == np.sign(s.mean())).sum())
    PAT.append((f'{DN[w]}요일(UTC) 하루', len(s), m, t, s[s.index < cutD].mean() * 1e4, s[s.index >= cutD].mean() * 1e4, f'{same}/{len(yr)}'))
# 펀딩 정산(00·08·16 UTC) 앞뒤 1시간
fh = r1.index.hour
pat('펀딩 정산 직전 1시간(07·15·23시 봉)', r1[np.isin(fh, [7, 15, 23])])
pat('펀딩 정산 직후 1시간(00·08·16시 봉)', r1[np.isin(fh, [0, 8, 16])])
# 큰 봉 다음(방향을 곱해 +면 이어감, −면 되돌림)
sd = r1.rolling(168, min_periods=100).std().shift(1)
big = (r1.abs() > 4 * sd)
dirn = np.sign(r1)
for k_ in (1, 4, 24):
    fwd = np.log(K.c).shift(-k_) - np.log(K.c); fwd = fwd.reindex(r1.index)
    pat(f'4σ 넘는 1시간봉 뒤 {k_}시간(같은 방향 +)', (fwd * dirn)[big])
fwd1 = (np.log(K.c).shift(-1) - np.log(K.c)).reindex(r1.index)
pat('1시간 수익률 다음 1시간(같은 방향 +, 전체)', fwd1 * dirn)
fwd24 = (np.log(kd).shift(-1) - np.log(kd)).reindex(rd.index)
PAT_AC = []
for nm, a, b in [('1시간 수익률 자기상관(1시간 뒤)', r1, r1.shift(-1)), ('하루 수익률 자기상관(1일 뒤)', rd, rd.shift(-1)),
                 ('1시간 |수익률| 자기상관(변동성 뭉침)', r1.abs(), r1.abs().shift(-1)), ('하루 |수익률| 자기상관', rd.abs(), rd.abs().shift(-1))]:
    d = pd.concat([a, b], axis=1).dropna(); rho = d.iloc[:, 0].corr(d.iloc[:, 1]); PAT_AC.append((nm, len(d), rho, rho * math.sqrt(len(d))))
tbr = (K.tbq / K.qv).reindex(r1.index)
d = pd.DataFrame({'x': zroll(tbr, 168, 100), 'y': fwd1}).dropna()
PAT_AC.append(('1시간 테이커 매수 비율(z) ↔ 다음 1시간 수익률', len(d), d.x.corr(d.y), nw_t(d.x.values, d.y.values, 2)))

# ---------------- 다중검정 보정 ----------------
allp = [x[5] for x in TESTS] + [2 * (1 - 0.5 * math.erfc(-abs(x[3]) / math.sqrt(2))) for x in PAT]
m = len(allp); order = np.argsort(allp); thr = 0
for i, j in enumerate(order, 1):
    if allp[j] <= 0.10 * i / m: thr = allp[j]
say(f'\n시험 수 {m}개, FDR 10% 기준 p ≤ {thr:.4g}' + (' (통과 없음)' if thr == 0 else ''))

def fm(x, d=2): return ('+' if x >= 0 else '') + f'{x:.{d}f}'
say('\n## 일 단위: 지표 → 다음 N일 수익률')
say('NW t = Newey-West t(|t|≥2 참고, ★ = FDR 10% 통과). IC = 순위 상관(학습/검증). 상하위 차이 = 검증 구간에서 학습 기준 상위 20% − 하위 20%의 평균 수익률(%p)')
say('| 묶음 | 지표 | 기간 | 시작 | 표본 | NW t | IC 학습 | IC 검증 | 상하위 차이(검증) |')
say('|---|---|---|---|---|---|---|---|---|')
for g, nm, h, nn, t, p, a, b, sp, st in TESTS:
    star = '★' if thr and p <= thr else ''
    same = '' if (np.sign(a) == np.sign(b)) else ' (방향 바뀜)'
    say(f'| {g} | {nm} | {h} | {st} | {nn} | {fm(t)}{star} | {fm(a, 3)} | {fm(b, 3)}{same} | {fm(sp)} |')
say('\n## 시간·요일 패턴 (바이낸스 선물 1시간봉)')
say('평균은 bp(0.01%). 수수료 왕복 메이커 3bp·테이커 7.2bp. 해마다 = 같은 방향이었던 해 수')
say('| 패턴 | 표본 | 평균 bp | t | 학습 bp | 검증 bp | 해마다 |')
say('|---|---|---|---|---|---|---|')
for nm, nn, mm, t, a, b, yy in PAT:
    p = 2 * (1 - 0.5 * math.erfc(-abs(t) / math.sqrt(2))); star = '★' if thr and p <= thr else ''
    say(f'| {nm} | {nn} | {fm(mm)} | {fm(t)}{star} | {fm(a)} | {fm(b)} | {yy} |')
say('\n| 상관 | 표본 | ρ | t |'); say('|---|---|---|---|')
for nm, nn, rho, t in PAT_AC: say(f'| {nm} | {nn} | {fm(rho, 3)} | {fm(t)} |')

# 요약 후보: FDR 통과 + 학습·검증 같은 방향
say('\n## 후보 (FDR 10% 통과 + 학습·검증 같은 방향)')
c = 0
for g, nm, h, nn, t, p, a, b, sp, st in TESTS:
    if thr and p <= thr and np.sign(a) == np.sign(b): say(f'- {nm} → {h}: t {fm(t)}, IC {fm(a, 3)}/{fm(b, 3)}, 검증 상하위 {fm(sp)}%p'); c += 1
for nm, nn, mm, t, a, b, yy in PAT:
    p = 2 * (1 - 0.5 * math.erfc(-abs(t) / math.sqrt(2)))
    if thr and p <= thr and np.sign(a) == np.sign(b): say(f'- {nm}: 평균 {fm(mm)}bp, t {fm(t)}, 학습 {fm(a)} / 검증 {fm(b)}, 해마다 {yy}'); c += 1
if not c: say('- 없음')

if os.environ.get('GITHUB_STEP_SUMMARY'):
    open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('\n'.join(OUT) + '\n')
os.makedirs('out', exist_ok=True); open('out/edge_scan.md', 'w').write('\n'.join(OUT) + '\n')

# ---------------- 강건성 검사 (1차 결과의 후보만) ----------------
def nw_multi(X, y, lag):
    X = np.c_[np.ones(len(y)), np.asarray(X, float)]; y = np.asarray(y, float)
    XtX = np.linalg.inv(X.T @ X); b = XtX @ X.T @ y; e = y - X @ b; u = X * e[:, None]; S = u.T @ u
    for L in range(1, lag + 1):
        w = 1 - L / (lag + 1); G = u[L:].T @ u[:-L]; S += w * (G + G.T)
    V = XtX @ S @ XtX; return b[1:] / np.sqrt(np.diag(V)[1:])
say('\n## 강건성 검사')
# 1) 자기상관을 이분산에 강한 t로 다시
for nm, s in [('1시간', r1), ('하루', rd)]:
    d = pd.concat([s, s.shift(-1)], axis=1).dropna()
    say(f'- {nm} 수익률 1칸 뒤 자기상관: NW t {fm(nw_t(d.iloc[:, 0].values, d.iloc[:, 1].values, 5))} (단순 t는 위 표)')
    say('  ' + ', '.join(f'{y_}: {fm(d[d.index.year == y_].iloc[:, 0].corr(d[d.index.year == y_].iloc[:, 1]), 3)}' for y_ in sorted(set(d.index.year))))
# 2) 해마다 IC, 그리고 추세(지난 30일 수익률)를 같이 넣었을 때 남는지
mom30 = lp - lp.shift(30)
CAND = []
if len(MT.dropna(how='all')):
    CAND += [('상위 트레이더 롱숏(계정, z)', zroll(MT.top_acc, 180, 90)), ('전체 계정 롱숏(z)', zroll(MT['glob'], 180, 90)),
             ('OI 7일 변화 − 가격 7일 변화', (MT.oiv / MT.oiv.shift(7) - 1) - (P / P.shift(7) - 1))]
if 'CapMVRVCur' in CM: CAND += [('MVRV 365일 z', L1(zroll(CM.CapMVRVCur)))]
if 'FlowInExNtv' in CM: CAND += [('거래소 유입량 7일 z', L1(zroll(CM.FlowInExNtv.rolling(7).mean())))]
if len(FG): CAND += [('공포탐욕지수', L1(FG))]
for nm, x in CAND:
    for h in (7, 30):
        fr = lp.shift(-h) - lp
        d = pd.DataFrame({'x': x, 'm': mom30, 'y': fr}).replace([np.inf, -np.inf], np.nan).dropna()
        if len(d) < 300: continue
        xs = (d.x - d.x.mean()) / d.x.std(); ms_ = (d.m - d.m.mean()) / d.m.std()
        t2 = nw_multi(np.c_[xs, ms_], d.y.values, h + 5)
        yr = ', '.join(f'{y_}: {fm(g.x.rank().corr(g.y.rank()), 2)}' for y_, g in d.groupby(d.index.year) if len(g) > 100)
        say(f'- {nm} → {h}일: 추세 함께 넣은 NW t {fm(t2[0])} (추세 {fm(t2[1])}) · 해마다 IC {yr}')
# 3) 롱숏 비율 역발상 간단 규칙: z < −1 롱, z > +1 숏, 그 사이 쉼. 하루 보유, 매일 다시 판단, 바뀔 때만 테이커 수수료 0.036%×2
rdP = np.log(P).diff()
for nm, x in CAND[:2]:
    z = x.dropna(); pos = pd.Series(np.where(z < -1, 1, np.where(z > 1, -1, 0)), index=z.index)
    ret = (pos * rdP.shift(-1).reindex(z.index)).dropna(); turn = pos.diff().abs().fillna(0).reindex(ret.index)
    net = ret - turn * 0.00036 * 2 / 2
    bh = rdP.shift(-1).reindex(ret.index)
    sh = lambda s: s.mean() / s.std() * math.sqrt(365) if s.std() > 0 else 0
    say(f'- 규칙 [{nm}: z<−1 롱 / z>+1 숏] {ret.index[0]:%Y-%m}~: 포지션 있는 날 {int((pos.reindex(ret.index) != 0).sum())}/{len(ret)}일, 연 수익(수수료 뒤) {fm(net.sum() / len(net) * 365 * 100, 1)}%, 샤프 {fm(sh(net))} · 그냥 보유 연 {fm(bh.mean() * 365 * 100, 1)}%, 샤프 {fm(sh(bh))}')
    say('  해마다(수수료 뒤 %): ' + ', '.join(f'{y_}: {fm(g.sum() * 100, 1)}' for y_, g in net.groupby(net.index.year)))
    lo = ret[pos.reindex(ret.index) == 1]; sho = ret[pos.reindex(ret.index) == -1]
    say(f'  롱 쪽 하루 수익 평균 {fm(lo.mean() * 1e4)}bp ({len(lo)}일) · 숏 쪽 하루 수익 평균 {fm(sho.mean() * 1e4)}bp ({len(sho)}일)')
# 4) UTC 21·22시 봉: 요일별
for h in (21, 22):
    s = r1[r1.index.hour == h]
    say(f'- UTC {h}시 봉 요일별 평균 bp: ' + ', '.join(f'{DN[w]} {fm(s[s.index.dayofweek == w].mean() * 1e4, 1)}' for w in range(7)))
if os.environ.get('GITHUB_STEP_SUMMARY'):
    open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('\n'.join(OUT[OUT.index('\n## 강건성 검사'):]) + '\n')
open('out/edge_scan.md', 'w').write('\n'.join(OUT) + '\n')
