# -*- coding: utf-8 -*-
"""베이즈식 로지스틱 모델: '연구 근거(사전)' + '기록(데이터)'.

p(익절1이 손절보다 먼저) = sigmoid(b0 + Σ b_k x_k)

학습 = 다음 값을 최대화 (MAP 추정)
  Σ w_i·[로그우도]  -  ½ Σ_k (b_k - prior_k)² / sd_k²
- 데이터가 적거나 효과가 없으면 b_k는 연구 근거(prior) 근처에 머뭅니다.
- 데이터가 일관되게 다른 말을 하면 그쪽으로 옮겨 갑니다.
- 기록이 전혀 없는 요인(예: 과거 뉴스)은 연구 근거 값을 그대로 씁니다.
과최적화 방지 장치
  1) 사전 믿음으로 끌어당김(위 식의 두 번째 항)
  2) 겹치는 결과는 가중치를 낮춤 (6시간 결과를 1시간마다 찍으면 1/6)
  3) 새 모델은 '학습에 쓰지 않은 최근 25% 기간'에서 기존 모델보다 나아야만 채택
  4) 하루 변화폭 제한
"""
import math

from .knowledge import FACTOR_KEYS, FACTOR_INFO, INTERCEPT_PRIOR, INTERCEPT_SD

KEYS = ["_b0"] + FACTOR_KEYS


def prior_vec():
    mu = [INTERCEPT_PRIOR] + [FACTOR_INFO[k]["prior"] for k in FACTOR_KEYS]
    sd = [INTERCEPT_SD] + [FACTOR_INFO[k]["sd"] for k in FACTOR_KEYS]
    return mu, sd


def pad(b):
    """요인이 늘어난 뒤 예전 모델을 읽을 때: 없는 요인은 연구 출발 값으로 채움"""
    mu, _ = prior_vec()
    return list(b) + mu[len(b):] if len(b) < len(mu) else list(b)


def vec(feats):
    return [1.0] + [float(feats.get(k, 0.0)) for k in FACTOR_KEYS]


def sigmoid(z):
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def dot(b, x):
    return sum(bi * xi for bi, xi in zip(b, x))


def predict(b, x):
    return sigmoid(dot(b, x))


def _solve(A, g):
    """가우스 소거 (대칭 양정치)"""
    n = len(g)
    M = [row[:] + [g[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        if abs(piv) < 1e-12:
            continue
        for r in range(c + 1, n):
            f = M[r][c] / piv
            if f:
                Mr, Mc = M[r], M[c]
                for k in range(c, n + 1):
                    Mr[k] -= f * Mc[k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = M[r][n] - sum(M[r][k] * x[k] for k in range(r + 1, n))
        x[r] = s / M[r][r] if abs(M[r][r]) > 1e-12 else 0.0
    return x


def fit(X, y, w, mu=None, sd=None, init=None, iters=12, tol=1e-6):
    """뉴턴법 MAP 로지스틱"""
    if mu is None:
        mu, sd = prior_vec()
    d = len(mu)
    b = list(init or mu)
    inv = [1 / (s * s) for s in sd]
    for _ in range(iters):
        g = [-(b[k] - mu[k]) * inv[k] for k in range(d)]
        H = [[0.0] * d for _ in range(d)]
        for k in range(d):
            H[k][k] = inv[k]
        for xi, yi, wi in zip(X, y, w):
            p = sigmoid(dot(b, xi))
            r = wi * (yi - p)
            q = wi * p * (1 - p)
            nz = [(k, v) for k, v in enumerate(xi) if v != 0.0]
            for k, v in nz:
                g[k] += r * v
                qv = q * v
                Hk = H[k]
                for m, u in nz:
                    if m >= k:
                        Hk[m] += qv * u
        for k in range(d):
            for m in range(k):
                H[k][m] = H[m][k]
        step = _solve(H, g)
        b = [bi + si for bi, si in zip(b, step)]
        if max(abs(s) for s in step) < tol:
            break
    return b


# ---------------------------------------------------------------- 평가
def metrics(b, X, y, w=None):
    if not X:
        return {}
    w = w or [1.0] * len(X)
    ps = [min(max(predict(b, x), 1e-6), 1 - 1e-6) for x in X]
    W = sum(w)
    ll = -sum(wi * (yi * math.log(p) + (1 - yi) * math.log(1 - p)) for p, yi, wi in zip(ps, y, w)) / W
    brier = sum(wi * (p - yi) ** 2 for p, yi, wi in zip(ps, y, w)) / W
    return {"logloss": ll, "brier": brier, "auc": auc(ps, y), "n": len(X),
            "mean_p": sum(ps) / len(ps), "win_rate": sum(y) / len(y)}


def auc(ps, y):
    pos = sum(y)
    neg = len(y) - pos
    if pos == 0 or neg == 0:
        return None
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    rank_sum, i = 0.0, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and ps[order[j + 1]] == ps[order[i]]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            if y[order[k]]:
                rank_sum += r
        i = j + 1
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)


def calibration(b, X, y, bins=6):
    ps = [predict(b, x) for x in X]
    edges = sorted(ps)
    out = []
    n = len(ps)
    if n < bins * 10:
        return out
    cuts = [edges[int(n * k / bins)] for k in range(1, bins)]
    groups = [[] for _ in range(bins)]
    for p, yi in zip(ps, y):
        k = sum(1 for c in cuts if p > c)
        groups[k].append((p, yi))
    for g in groups:
        if g:
            out.append((sum(p for p, _ in g) / len(g), sum(v for _, v in g) / len(g), len(g)))
    return out


def ev_of(p, rr, cost_r):
    """기대값(R). 시간 초과는 보수적으로 손실처럼 계산"""
    return p * (rr - cost_r) - (1 - p) * (1 + cost_r)


def tune_threshold(b, rows, default, lo, hi, min_trades=30):
    """검증 구간에서 EV 기준선을 정함. rows: (x, rr, cost, r_net)"""
    grid = [round(0.0 + 0.025 * k, 3) for k in range(0, 21)]
    best, best_tot, table = None, -1e9, []
    for th in grid:
        rs = [r for x, rr, c, r in rows if ev_of(predict(b, x), rr, c) >= th]
        if len(rs) >= min_trades:
            tot = sum(rs)
            table.append((th, len(rs), tot / len(rs)))
            if tot > best_tot and tot > 0:
                best, best_tot = th, tot
    if best is None:
        return hi, table, False
    return min(hi, max(lo, 0.5 * default + 0.5 * best)), table, True
