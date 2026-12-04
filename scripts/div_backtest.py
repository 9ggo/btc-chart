"""RSI 다이버전스 백테스트: 일반형 vs 히든, 신호 뒤 N봉 수익률을 무작위 시점과 비교.

신호 찾기는 사이트(index.html RSI 패널)와 같음:
  RSI(14, Wilder) 고점·저점 = 좌우 5봉 기준(왼쪽은 같아도 됨, 오른쪽은 더 커야/작아야 함)
  둘째 점 p에서 5~60봉 앞의 같은 종류 점 q를 가까운 것부터 보며 조건이 맞고 두 점을 잇는 선을 RSI가 뚫지 않는 첫 q와 짝
  일반 상승: RSI(q)<30, RSI(p)>RSI(q), 저가(p)<저가(q)   일반 하락: RSI(q)>70, RSI(p)<RSI(q), 고가(p)>고가(q)
  히든 상승: RSI(p)<RSI(q), RSI(p)<50, 저가(p)>저가(q)    히든 하락: RSI(p)>RSI(q), RSI(p)>50, 고가(p)<고가(q)
  한 점에서 시작하는 선·끝나는 선은 종류별로 하나씩만(사이트와 같음)
진입: p가 고점·저점으로 확정되는 봉(p+5) 종가 → 앞을 보지 않음
결과: 진입 뒤 H봉 수익률(상승 신호는 +, 하락 신호는 부호 반대) — %와 ATR 배수
비교: 같은 방향으로 아무 봉에서나 들어갔을 때(무작위)의 평균. 차이(edge)와 t값, 앞/뒤 절반 따로, EMA200 위/아래(추세 방향과 같은지) 따로
비용: 왕복 0.1%(시장가 수수료 기준)를 뺀 순수익도 같이
"""
import io, json, os, sys, zipfile, urllib.request
from datetime import date
import numpy as np

LB, MINR, MAXR = 5, 5, 60
HS = [6, 12, 24, 48]
TFS = ['15m', '1h', '4h']
if os.environ.get('DIV_TFS'): TFS = os.environ['DIV_TFS'].split(',')  # 예: 6h,8h,12h
START = (2020, 1)
FEE = 0.001


def months(start, end):
    y, m = start
    while (y, m) <= end:
        yield y, m
        m += 1
        if m == 13: y, m = y + 1, 1


def load(tf, cache='data'):
    os.makedirs(cache, exist_ok=True)
    today = date.today(); end = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    rows = []
    for y, m in months(START, end):
        fn = f'{cache}/BTCUSDT-{tf}-{y}-{m:02d}.csv'
        if not os.path.exists(fn):
            url = f'https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/{tf}/BTCUSDT-{tf}-{y}-{m:02d}.zip'
            try:
                with urllib.request.urlopen(url, timeout=60) as r: z = zipfile.ZipFile(io.BytesIO(r.read()))
                open(fn, 'wb').write(z.read(z.namelist()[0]))
            except Exception as e:
                print('skip', url, e, file=sys.stderr); continue
        for line in open(fn):
            p = line.split(',')
            if not p[0].isdigit(): continue
            rows.append((int(p[0]), float(p[2]), float(p[3]), float(p[4])))
    rows.sort(); a = np.array(rows)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]


def rsi_wilder(c, n=14):
    r = np.full(len(c), np.nan); ag = al = 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]; g = max(d, 0.0); l = max(-d, 0.0)
        if i <= n: ag += g / n; al += l / n
        else: ag = (ag * (n - 1) + g) / n; al = (al * (n - 1) + l) / n
        if i >= n: r[i] = 50.0 if (al == 0 and ag == 0) else (100.0 if al == 0 else 100 - 100 / (1 + ag / al))
    return r


def atr14(h, l, c):
    tr = np.maximum(h - l, np.maximum(abs(h - np.roll(c, 1)), abs(l - np.roll(c, 1)))); tr[0] = h[0] - l[0]
    out = np.empty_like(tr); out[0] = tr[0]
    for i in range(1, len(tr)): out[i] = (out[i - 1] * 13 + tr[i]) / 14
    return out


def ema(c, n):
    out = np.empty_like(c); k = 2 / (n + 1); out[0] = c[0]
    for i in range(1, len(c)): out[i] = c[i] * k + out[i - 1] * (1 - k)
    return out


def pivots(r):
    n = len(r); lo, hi = [], []
    for g in range(LB, n - LB):
        v = r[g]
        if np.isnan(v): continue
        a = r[g - LB:g]; b = r[g + 1:g + 1 + LB]
        if np.isnan(a).any() or np.isnan(b).any(): continue
        if (a <= v).all() and (b < v).all(): hi.append(g)
        if (a >= v).all() and (b > v).all(): lo.append(g)
    return lo, hi


def find(r, h, l, P, high, kind):
    """kind: 'reg' | 'hid'. 반환: [(q, p)]"""
    out, usedQ, usedP = [], set(), set()
    for j, p in enumerate(P):
        rp = r[p]; got = -1
        for i in range(j - 1, -1, -1):
            q = P[i]
            if p - q > MAXR: break
            if p - q < MINR: continue
            rq = r[q]
            if kind == 'reg':
                ok = (rq > 70 and rp < rq and h[p] > h[q]) if high else (rq < 30 and rp > rq and l[p] < l[q])
            else:
                ok = (rp > rq and rp > 50 and h[p] < h[q]) if high else (rp < rq and rp < 50 and l[p] > l[q])
            if not ok: continue
            seg = r[q + 1:p]; ln = rq + (rp - rq) * (np.arange(q + 1, p) - q) / (p - q)
            if np.isnan(seg).any() or ((seg > ln).any() if high else (seg < ln).any()): continue
            got = q; break
        if got < 0 or got in usedQ or p in usedP: continue
        usedQ.add(got); usedP.add(p); out.append((got, p))
    return out


def tstat(x):
    x = np.asarray(x); return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else 0.0


def run(tf):
    t, h, l, c = load(tf)
    n = len(c); r = rsi_wilder(c); atr = atr14(h, l, c); e200 = ema(c, 200)
    lo, hi = pivots(r)
    res = {'tf': tf, 'bars': n, 'from': int(t[0]), 'to': int(t[-1]), 'groups': {}}
    # 무작위 기준: 모든 봉에서 같은 방향으로 들어갔을 때 H봉 수익률(%)
    base = {}
    for H in HS:
        f = np.full(n, np.nan); f[:n - H] = (c[H:] / c[:n - H] - 1) * 100
        base[H] = f
    for kind in ['reg', 'hid']:
        for high in [False, True]:
            sig = find(r, h, l, hi if high else lo, high, kind)
            name = f"{'일반' if kind == 'reg' else '히든'} {'하락' if high else '상승'}"
            sgn = -1 if high else 1
            ents = [p + LB for q, p in sig if p + LB < n - max(HS)]
            g = {'count': len(ents)}
            for H in HS:
                bf = base[H]; valid = ~np.isnan(bf); rnd = sgn * bf[valid]
                x = np.array([sgn * bf[i] for i in ents])
                xa = np.array([sgn * (c[i + H] - c[i]) / atr[i] for i in ents])
                half = len(ents) // 2
                trend_with = np.array([sgn * bf[i] for i in ents if (c[i] > e200[i]) == (not high)])
                trend_against = np.array([sgn * bf[i] for i in ents if (c[i] > e200[i]) != (not high)])
                g[f'H{H}'] = {
                    'mean_pct': float(x.mean()) if len(x) else None,
                    'rand_pct': float(rnd.mean()),
                    'edge_pct': float(x.mean() - rnd.mean()) if len(x) else None,
                    't': tstat(x - rnd.mean()) if len(x) else 0,
                    'win': float((x > 0).mean()) if len(x) else None,
                    'rand_win': float((rnd > 0).mean()),
                    'net_pct': float(x.mean() - FEE * 100) if len(x) else None,
                    'mean_atr': float(xa.mean()) if len(xa) else None,
                    'edge_1st_half': float(x[:half].mean() - rnd.mean()) if half > 2 else None,
                    'edge_2nd_half': float(x[half:].mean() - rnd.mean()) if len(x) - half > 2 else None,
                    'with_trend_n': len(trend_with), 'with_trend_edge': float(trend_with.mean() - rnd.mean()) if len(trend_with) > 2 else None,
                    'against_trend_n': len(trend_against), 'against_trend_edge': float(trend_against.mean() - rnd.mean()) if len(trend_against) > 2 else None,
                }
            res['groups'][name] = g
    return res


W_OV = 10   # 겹침: 일반 신호 진입 앞뒤 10봉 안에 히든 신호 진입이 있으면


def overlap(tf):
    """일반과 히든이 겹칠 때 일반을 무시하면? → 일반을 '겹침 없음 / 반대 방향 히든과 겹침 / 같은 방향 히든과 겹침'으로 나눠 비교,
    그리고 전략 '히든 전부 + 겹치지 않은 일반'을 '일반+히든 전부'와 비교"""
    t, h, l, c = load(tf)
    n = len(c); r = rsi_wilder(c); lo, hi = pivots(r)
    sigs = []   # (entry, dir(+1/-1), kind)
    for kind in ['reg', 'hid']:
        for high in [False, True]:
            for q, p in find(r, h, l, hi if high else lo, high, kind):
                if p + LB < n - max(HS): sigs.append((p + LB, -1 if high else 1, kind))
    reg = [s_ for s_ in sigs if s_[2] == 'reg']; hid = [s_ for s_ in sigs if s_[2] == 'hid']
    hid_e = np.array(sorted(e for e, d, k in hid)); hid_d = {e: d for e, d, k in hid}
    def ov(e, d):
        near = hid_e[(hid_e >= e - W_OV) & (hid_e <= e + W_OV)]
        if not len(near): return 'none'
        return 'opp' if any(hid_d[x] != d for x in near) else 'same'
    cls = {'none': [], 'opp': [], 'same': []}
    for e, d, k in reg: cls[ov(e, d)].append((e, d))
    out = {'tf': tf, 'W': W_OV, 'groups': {}}
    for H in HS:
        f = np.full(n, np.nan); f[:n - H] = (c[H:] / c[:n - H] - 1) * 100; v = ~np.isnan(f)
        drift = f[v].mean()   # 무작위 롱 평균. 방향 d면 무작위 기대값은 d*drift
        def stat(lst):
            if len(lst) < 3: return {'n': len(lst)}
            x = np.array([d * f[e] - d * drift for e, d in lst])
            return {'n': len(lst), 'edge_pct': float(x.mean()), 't': tstat(x), 'win': float(np.mean([d * f[e] > 0 for e, d in lst]))}
        g = {
            '일반 전부': stat([(e, d) for e, d, k in reg]),
            '일반 · 겹침 없음': stat(cls['none']),
            '일반 · 반대 방향 히든과 겹침(무시할 것)': stat(cls['opp']),
            '일반 · 같은 방향 히든과 겹침': stat(cls['same']),
            '히든 전부': stat([(e, d) for e, d, k in hid]),
            '전략A: 일반+히든 전부': stat([(e, d) for e, d, k in sigs]),
            '전략B: 히든 전부 + 반대 히든과 안 겹친 일반': stat([(e, d) for e, d, k in hid] + cls['none'] + cls['same']),
        }
        out['groups'][f'H{H}'] = g
    return out


def pending(tf='1h', K=1):
    """확인 중(오른쪽 K봉만 지난) 상승 다이버전스 후보가 5봉을 채워 확정될 확률 + 지금(후보+K봉 종가)에 들어갔을 때 수익.
    후보: 왼쪽 5봉은 RSI가 같거나 높고, 오른쪽 K봉은 RSI가 더 높음(사이트 '확인 중'과 같음). 앞선 확정 저점(5~60봉 전, RSI<30, 가격 더 낮은 저점 아님…)과 일반 상승 조건."""
    t, h, l, c = load(tf); n = len(c); r = rsi_wilder(c); lo, hi = pivots(r)
    lo_arr = np.array(lo); rows = []
    for i in range(LB + 70, n - 60):
        v = r[i]
        if np.isnan(v): continue
        a = r[i - LB:i]
        if not (a >= v).all() or not (r[i + 1:i + 1 + K] > v).all(): continue
        prev = lo_arr[(lo_arr <= i - MINR) & (lo_arr >= i - MAXR) & (lo_arr + LB <= i + K)]   # 지금 시점에 이미 확정된 저점만
        q = -1
        for qq in prev[::-1]:
            rq = r[qq]
            if not (rq < 30 and v > rq and l[i] < l[qq]): continue
            seg = r[qq + 1:i]; ln = rq + (v - rq) * (np.arange(qq + 1, i) - qq) / (i - qq)
            if np.isnan(seg).any() or (seg < ln).any(): continue
            q = qq; break
        if q < 0: continue
        conf = bool((r[i + 1:i + 1 + LB] > v).all())
        e = i + K; rows.append((r[q], v, conf, *[(c[e + H] / c[e] - 1) * 100 for H in HS]))
    R = np.array(rows, dtype=float); out = {'tf': tf, 'K': K, 'n': len(R)}
    f = np.full(n, np.nan); 
    for H in HS:
        f2 = np.full(n, np.nan); f2[:n - H] = (c[H:] / c[:n - H] - 1) * 100; out[f'rand{H}'] = float(np.nanmean(f2))
    def grp(m, name):
        x = R[m]; d = {'n': int(m.sum()), 'p_confirm': float(x[:, 2].mean()) if len(x) else None}
        for j, H in enumerate(HS):
            if len(x) > 2: d[f'H{H}'] = {'mean': float(x[:, 3 + j].mean()), 'edge': float(x[:, 3 + j].mean() - out[f'rand{H}']), 't': tstat(x[:, 3 + j] - out[f'rand{H}']), 'win': float((x[:, 3 + j] > 0).mean())}
        out[name] = d
    allm = np.ones(len(R), bool); grp(allm, '전체'); grp(R[:, 0] < 20, '첫 점 RSI<20'); grp(R[:, 0] < 15, '첫 점 RSI<15')
    grp(R[:, 2] == 1, '나중에 확정된 것'); grp(R[:, 2] == 0, '확정 실패한 것')
    return out


def selftest():
    """무작위 보행 가격에서는 어떤 신호도 무작위와 차이가 없어야 함(앞을 보는 실수 점검)"""
    rng = np.random.default_rng(1); n = 60000
    c = 30000 * np.exp(np.cumsum(rng.normal(0, 0.004, n))); h = c * (1 + abs(rng.normal(0, .002, n))); l = c * (1 - abs(rng.normal(0, .002, n)))
    r = rsi_wilder(c); lo, hi = pivots(r); worst = 0
    for kind in ['reg', 'hid']:
        for high in [False, True]:
            sig = find(r, h, l, hi if high else lo, high, kind); sgn = -1 if high else 1
            ents = [p + LB for q, p in sig if p + LB < n - 48]
            x = np.array([sgn * (c[i + 24] / c[i] - 1) * 100 for i in ents])
            worst = max(worst, abs(tstat(x))); print(f'selftest {kind} {"H" if high else "L"}: n={len(x)} t={tstat(x):.2f}')
    print('selftest worst |t| =', round(worst, 2), '(3 넘으면 앞을 보는 실수 의심)')
    return worst


if __name__ == '__main__':
    st = selftest()
    if os.environ.get('DIV_MODE') == 'pending':
        res = [pending('1h', 1), pending('1h', 2), pending('15m', 1), pending('4h', 1)]
        md = json.dumps(res, ensure_ascii=False, indent=1); open('div_result.md', 'w').write(md); print(md); sys.exit(0)
    ONLY_OV = os.environ.get('DIV_MODE') == 'overlap'
    out = {'selftest_worst_t': st, 'results': [] if ONLY_OV else [run(tf) for tf in TFS], 'overlap': [overlap(tf) for tf in TFS]}
    json.dump(out, open('div_result.json', 'w'), ensure_ascii=False, indent=1)
    lines = ['# RSI 다이버전스 백테스트', f'자체 점검(무작위 보행) 최대 |t| = {st:.2f}', '']
    for res in out['results']:
        lines += [f"## {res['tf']} ({res['bars']}봉)", '', '| 신호 | 개수 | H | 평균% | 무작위% | 차이% | t | 승률 | 무작위 승률 | 수수료 뺀% | 앞절반 차이 | 뒷절반 차이 | 추세 같은 쪽 차이(n) | 추세 반대 차이(n) |', '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
        f = lambda v, d=3: '-' if v is None else f'{v:.{d}f}'
        for name, g in res['groups'].items():
            for H in HS:
                s = g[f'H{H}']
                lines.append(f"| {name} | {g['count']} | {H} | {f(s['mean_pct'])} | {f(s['rand_pct'])} | {f(s['edge_pct'])} | {s['t']:.2f} | {f(s['win'],2)} | {f(s['rand_win'],2)} | {f(s['net_pct'])} | {f(s['edge_1st_half'])} | {f(s['edge_2nd_half'])} | {f(s['with_trend_edge'])} ({s['with_trend_n']}) | {f(s['against_trend_edge'])} ({s['against_trend_n']}) |")
        lines.append('')
    lines += ['# 일반·히든 겹침 분석', f'겹침 = 일반 신호 진입 앞뒤 {W_OV}봉 안에 히든 신호 진입', '']
    for ov_ in out['overlap']:
        lines += [f"## {ov_['tf']}", '', '| 묶음 | H | 개수 | 차이% | t | 승률 |', '|---|---|---|---|---|---|']
        for H in HS:
            for name, s in ov_['groups'][f'H{H}'].items():
                lines.append(f"| {name} | {H} | {s['n']} | {s.get('edge_pct', float('nan')):.3f} | {s.get('t', 0):.2f} | {s.get('win', float('nan')):.2f} |")
        lines.append('')
    md = '\n'.join(lines); open('div_result.md', 'w').write(md); print(md)
    if os.environ.get('GITHUB_STEP_SUMMARY'): open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write(md)
