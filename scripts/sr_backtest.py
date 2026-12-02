"""지지·저항 구간 백테스트: 고점·저점이 n번 모인 구간에 가격이 닿았을 때 튕기는 비율 vs 무작위 가격대.

구간 계산은 사이트(index.html의 'sr')와 같음:
  찾는 범위 LB봉 안의 확정 고점·저점(좌우 S봉) → 가격순 정렬 → ATR(14)×0.6 안이면 같은 구간으로 묶음 → 2개 이상만 구간
  점수 = 개수 + 최근 가중 → 현재가 위(저항)·아래(지지)에서 점수 높은 순으로 CNT개 (화면에 보이는 것과 같음)
판정 (봉 i가 마감된 시점의 구간, 다음 봉부터):
  지지 구간 [lo, hi]에 다음 봉 저가가 닿으면 '터치'
  그 뒤 H봉 안에 종가가 hi + 1×ATR 이상이면 '튕김', 그보다 먼저 종가가 lo - 0.25×ATR 아래면 '돌파', 둘 다 없으면 '미결'(제외)
  저항은 위아래 반대
속도: 봉 i 종가가 구간 안에 있을 때, 다음 1봉·4봉 동안 움직인 크기(ATR 배수)와 다음 봉 고저폭을 구간 밖(무작위 가격대 안)과 비교
비교: 같은 구간을 ±0.75~3 ATR 옮긴 '무작위 가격대'(실제 구간과 겹치면 버림)에 같은 규칙 적용
"""
import io, json, os, sys, zipfile, urllib.request, random
from datetime import date
import numpy as np

LB, S, CNT, H = 450, 5, 2, 48
BOUNCE_ATR, BREAK_ATR = 1.0, 0.25
TFS = ['15m', '1h', '4h']
START = (2020, 1)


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


def atr14(h, l, c):
    tr = np.maximum(h - l, np.maximum(abs(h - np.roll(c, 1)), abs(l - np.roll(c, 1)))); tr[0] = h[0] - l[0]
    out = np.empty_like(tr); out[0] = tr[0]
    for i in range(1, len(tr)): out[i] = (out[i - 1] * 13 + tr[i]) / 14
    return out


def pivots(h, l):
    n = len(h); ph = np.zeros(n, bool); pl = np.zeros(n, bool)
    for i in range(S, n - S):
        L, R = slice(i - S, i), slice(i + 1, i + S + 1)
        ph[i] = h[L].max() <= h[i] and h[R].max() < h[i]
        pl[i] = l[L].min() >= l[i] and l[R].min() > l[i]
    return ph, pl


def zones_at(i, h, l, ph, pl, atr):
    g0 = max(0, i - LB)
    idx = range(g0 + S, i - S + 1)   # 오른쪽 S봉까지 마감돼야 확정
    pv = [(h[k], k) for k in idx if ph[k]] + [(l[k], k) for k in idx if pl[k]]
    pv.sort()
    W = atr[i] * 0.6; zs = []; z = None
    for p, k in pv:
        if z and (p - z['lo'] <= W or (p - z['hi'] <= W * 0.4 and p - z['lo'] <= W * 1.6)):
            z['m'].append(k); z['hi'] = p
        else:
            z = {'lo': p, 'hi': p, 'm': [k]}; zs.append(z)
    span = max(1, i - g0); out = []
    for z in zs:
        if len(z['m']) < 2: continue
        lo, hi, mn = z['lo'], z['hi'], atr[i] * 0.25
        if hi - lo < mn: c0 = (lo + hi) / 2; lo, hi = c0 - mn / 2, c0 + mn / 2
        out.append({'lo': lo, 'hi': hi, 'n': len(z['m']), 'sc': sum(1 + (k - g0) / span for k in z['m']), 'g': min(z['m'])})
    return out


def outcome(i, side, lo, hi, h, l, c, atr):
    """봉 i+1이 닿았는지, 닿았으면 결과 1(튕김)/0(돌파)/None(미결). 닿지 않으면 -1"""
    j = i + 1
    if side == 's' and l[j] > hi: return -1, j
    if side == 'r' and h[j] < lo: return -1, j
    a = atr[i]
    for k in range(j, min(len(c), j + H)):
        if side == 's':
            if c[k] < lo - BREAK_ATR * a: return 0, k
            if c[k] >= hi + BOUNCE_ATR * a: return 1, k
        else:
            if c[k] > hi + BREAK_ATR * a: return 0, k
            if c[k] <= lo - BOUNCE_ATR * a: return 1, k
    return None, j + H


def run(t, h, l, c, label=''):
    atr = atr14(h, l, c); ph, pl = pivots(h, l)
    rng = random.Random(7); off = {}; busy = {}
    ev = []   # (n, real?, result, side, time)
    sp = {1: [], 0: []}   # 속도: real(1)/무작위(0) → (1봉 이동, 4봉 이동, 다음 봉 고저폭) ATR 배수
    for i in range(LB, len(c) - 5):
        zs = zones_at(i, h, l, ph, pl, atr); px = c[i]
        # 매물대 안 속도: 지금 종가가 실제 구간 안 / (실제 구간 밖이면서) 무작위로 옮긴 구간 안
        inr = any(z['lo'] <= px <= z['hi'] for z in zs); a = atr[i]
        m = (abs(c[i + 1] - px) / a, abs(c[i + 4] - px) / a, (h[i + 1] - l[i + 1]) / a, t[i])
        if inr: sp[1].append(m)
        else:
            for z in zs:
                key = (z['g'], 'v')
                if key not in off: off[key] = rng.choice([-1, 1]) * rng.uniform(0.75, 3.0)
                d = off[key] * a
                if z['lo'] + d <= px <= z['hi'] + d: sp[0].append(m); break
        for side in 's', 'r':
            cand = [z for z in zs if (z['hi'] < px if side == 's' else z['lo'] > px)]
            cand.sort(key=lambda z: -z['sc'])
            for z in cand[:CNT]:
                key = (z['g'], side)
                # 한 번 닿으면 결과가 날 때까지(또는 H봉) 같은 구간은 다시 세지 않음 → 근처에서 맴도는 동안 같은 사건이 여러 번 세지지 않게
                if busy.get((key, 1), -1) < i + 1:
                    r, k = outcome(i, side, z['lo'], z['hi'], h, l, c, atr)
                    if r != -1:
                        busy[(key, 1)] = k
                        if r is not None: ev.append((z['n'], 1, r, side, t[i]))   # 무작위 짝: 구간마다 고정된 이동량 (ATR 배수)
                if key not in off: off[key] = rng.choice([-1, 1]) * rng.uniform(0.75, 3.0)
                d = off[key] * atr[i]; lo2, hi2 = z['lo'] + d, z['hi'] + d
                if busy.get((key, 0), -1) < i + 1 and (hi2 < px if side == 's' else lo2 > px) and not any(lo2 <= q['hi'] and hi2 >= q['lo'] for q in zs):
                    r2, k2 = outcome(i, side, lo2, hi2, h, l, c, atr)
                    if r2 != -1:
                        busy[(key, 0)] = k2
                        if r2 is not None: ev.append((z['n'], 0, r2, side, t[i]))
    return ev, sp


def spd(sp, lo=-1e30, hi=1e30):
    o = {}
    for k, nm in ((1, 'in_zone'), (0, 'in_rand')):
        xs = np.array([m[:3] for m in sp[k] if lo <= m[3] < hi]) if sp[k] else np.zeros((0, 3))
        o[nm] = {'bars': len(xs), 'move1': round(float(xs[:, 0].mean()), 3) if len(xs) else None, 'move4': round(float(xs[:, 1].mean()), 3) if len(xs) else None, 'range1': round(float(xs[:, 2].mean()), 3) if len(xs) else None}
    return o


def summarize(ev, split_t):
    def tab(sel):
        res = {}
        for nb in ['2', '3', '4', '5', '6', '7+', 'all']:
            def ok(n): return nb == 'all' or (nb == '7+' and n >= 7) or (nb.isdigit() and n == int(nb))
            row = {}
            for real in (1, 0):
                xs = [e[2] for e in sel if e[1] == real and ok(e[0])]
                row['real' if real else 'rand'] = {'n': len(xs), 'bounce': round(sum(xs) / len(xs), 3) if xs else None}
            res[nb] = row
        return res
    return {'all': tab(ev), 'early': tab([e for e in ev if e[4] < split_t]), 'late': tab([e for e in ev if e[4] >= split_t])}


def selftest():
    """무작위 걷기(아무 규칙 없는 가격)에선 실제 구간과 무작위 가격대의 튕김 비율이 같아야 함 → 미래 정보가 섞였는지 확인"""
    rs = np.random.default_rng(1); n = 30000
    c = 30000 * np.exp(np.cumsum(rs.normal(0, 0.004, n))); o = np.roll(c, 1); o[0] = c[0]
    h = np.maximum(o, c) * (1 + abs(rs.normal(0, 0.002, n))); l = np.minimum(o, c) * (1 - abs(rs.normal(0, 0.002, n)))
    ev, sp = run(np.arange(n), h, l, c)
    s = {'touch': summarize(ev, n // 2)['all']['all'], 'speed': spd(sp)}; print('SELFTEST random walk:', s); return s


if __name__ == '__main__':
    if '--selftest' in sys.argv: selftest(); sys.exit()
    out = {'params': {'LB': LB, 'S': S, 'CNT': CNT, 'H': H, 'bounce_atr': BOUNCE_ATR, 'break_atr': BREAK_ATR}, 'selftest': selftest()}
    for tf in TFS:
        t, h, l, c = load(tf); split = t[len(t) // 2]
        ev, sp = run(t, h, l, c)
        out[tf] = {'bars': len(c), 'from': int(t[0]), 'to': int(t[-1]), 'split': int(split), **summarize(ev, split), 'speed': {'all': spd(sp), 'early': spd(sp, hi=split), 'late': spd(sp, lo=split)}}
        print(tf, json.dumps(out[tf]['all']['all']), json.dumps(out[tf]['speed']['all']), flush=True)
    json.dump(out, open('sr_result.json', 'w'), indent=1)
    print(json.dumps(out, indent=1))
