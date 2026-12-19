# -*- coding: utf-8 -*-
"""시장 상태 -> 요인 값, 매매 계획(진입/손절/익절), 결과 채점.

실시간과 과거 재현이 '똑같은 함수'를 쓰도록 만든 것이 핵심입니다.
(실전과 백테스트가 다르게 계산되면 기록으로 배운 것이 실전에 맞지 않아요.)
"""
import bisect
import math
import re
from datetime import datetime, timezone

from .knowledge import NEWS_LEXICON, SHOCK_WORDS

M15 = 15 * 60 * 1000
H1 = 60 * 60 * 1000
H24 = 24 * H1


def clip(x, lo=-3.0, hi=3.0):
    return lo if x < lo else hi if x > hi else x


class Series:
    """시각순 [(ts, v...)] 에서 'ts 이전 마지막 값' 조회"""

    def __init__(self, rows):
        rows = sorted(rows or [])
        self.ts = [r[0] for r in rows]
        self.rows = rows

    def at(self, t, max_age=None):
        k = bisect.bisect_right(self.ts, t) - 1
        if k < 0:
            return None
        if max_age is not None and t - self.ts[k] > max_age:
            return None
        return self.rows[k]

    def window(self, t0, t1):
        a = bisect.bisect_right(self.ts, t0)
        b = bisect.bisect_right(self.ts, t1)
        return self.rows[a:b]

    def __len__(self):
        return len(self.rows)


# ---------------------------------------------------------------- 뉴스 채점
_STEMS = ("insolven", "accumulat", "assassinat", "liquidation")


def _pat(w):
    tail = "" if w in _STEMS else r"\b"
    return re.compile(r"\b" + re.escape(w) + tail, re.I)


_LEX = [(_pat(w), s) for w, s in NEWS_LEXICON]
_SHOCK = [_pat(w) for w in SHOCK_WORDS]


def score_headline(title):
    tone = sum(s for p, s in _LEX if p.search(title))
    shock = any(p.search(title) for p in _SHOCK)
    return max(-3, min(3, tone)), shock


def news_state(items, t):
    """최근 3시간을 지난 24시간 평균과 비교한 '변화량'으로 계산.
    (늘 있는 전쟁 뉴스 같은 배경 소음이 항상 신호로 잡히지 않게)"""
    if not items:
        return None
    r3 = [x for x in items if t - 3 * H1 <= x["ts"] <= t]
    r24 = [x for x in items if t - H24 <= x["ts"] <= t]
    if len(r24) < 5:
        return None
    sc3 = [score_headline(x["title"]) for x in r3]
    sc24 = [score_headline(x["title"]) for x in r24]
    tone3 = sum(s for s, _ in sc3) / max(1, len(sc3))
    tone24 = sum(s for s, _ in sc24) / max(1, len(sc24))
    shock3 = sum(1 for _, k in sc3 if k)
    shock24 = sum(1 for _, k in sc24 if k)
    top = sorted(((abs(s) + (2 if k else 0), x, s, k) for x, (s, k) in zip(r3, sc3)),
                 key=lambda z: -z[0])[:5]
    return {"tone": clip((tone3 - tone24) / 0.5),
            "shock": clip((shock3 - shock24 / 8.0) / 2.0, 0.0, 3.0),
            "n3": len(r3), "shock3": shock3,
            "top": [{"title": x["title"], "src": x["src"], "tone": s, "shock": k}
                    for _, x, s, k in top if s != 0 or k]}


# ---------------------------------------------------------------- 시장
class Market:
    """15분봉 + 보조 시계열. 지표는 한 번에 미리 계산."""

    def __init__(self, m15, series=None, events=None, news=None):
        self.cs = m15
        n = len(m15)
        self.n = n
        self.ts = [x["ts"] for x in m15]
        self.close_ts = [t + M15 for t in self.ts]
        o = [x["o"] for x in m15]
        h = self.h = [x["h"] for x in m15]
        l = self.l = [x["l"] for x in m15]
        c = self.c = [x["c"] for x in m15]
        v = self.v = [x["v"] for x in m15]
        self.o = o
        s = series or {}
        self.S = {k: Series(s.get(k)) for k in
                  ("funding", "oi", "taker", "ls", "fg", "dxy", "nasdaq", "us10y")}
        self.events = sorted(events or [])
        self.news = news or []

        # ATR(14, Wilder)
        self.atr = [0.0] * n
        a = None
        for i in range(n):
            pc = c[i - 1] if i else c[i]
            tr = max(h[i] - l[i], abs(h[i] - pc), abs(l[i] - pc))
            a = tr if a is None else (a * 13 + tr) / 14
            self.atr[i] = a
        # RSI(14)
        self.rsi = [50.0] * n
        g = ls_ = 0.0
        for i in range(1, n):
            ch = c[i] - c[i - 1]
            if i <= 14:
                g += max(ch, 0) / 14
                ls_ += max(-ch, 0) / 14
                continue
            g = (g * 13 + max(ch, 0)) / 14
            ls_ = (ls_ * 13 + max(-ch, 0)) / 14
            self.rsi[i] = 100 - 100 / (1 + g / ls_) if ls_ > 0 else 100.0
        # 15분 로그수익률, 하루(96봉) 표준편차, 거래량 평균
        self.ret = [0.0] + [math.log(c[i] / c[i - 1]) for i in range(1, n)]
        self.vol = [0.0] * n
        self.vavg = [0.0] * n
        s1 = s2 = sv = 0.0
        W = 96
        for i in range(n):
            r = self.ret[i]
            s1 += r
            s2 += r * r
            sv += v[i]
            if i >= W:
                r0 = self.ret[i - W]
                s1 -= r0
                s2 -= r0 * r0
                sv -= v[i - W]
            m = min(i + 1, W)
            var = max(s2 / m - (s1 / m) ** 2, 1e-12)
            self.vol[i] = math.sqrt(var)
            self.vavg[i] = sv / m
        # 1시간봉: 정시에 끝나는 15분봉에서 갱신되는 EMA50 / ATR
        self.ema1h = [None] * n
        self.atr1h = [None] * n
        e = a1 = None
        prev_c = None
        k = 2 / 51
        for i in range(n):
            if (self.close_ts[i] % H1) == 0 and i >= 3:
                hh = max(h[i - 3:i + 1])
                ll = min(l[i - 3:i + 1])
                cc = c[i]
                pc = prev_c if prev_c is not None else cc
                tr = max(hh - ll, abs(hh - pc), abs(ll - pc))
                a1 = tr if a1 is None else (a1 * 13 + tr) / 14
                e = cc if e is None else cc * k + e * (1 - k)
                prev_c = cc
            self.ema1h[i] = e
            self.atr1h[i] = a1
        # 스윙 고점/저점 (좌우 3봉). j번 봉은 j+3에서 확정
        K = 3
        self.piv_hi, self.piv_lo = [], []
        for j in range(K, n - K):
            if h[j] == max(h[j - K:j + K + 1]):
                self.piv_hi.append((j + K, j, h[j]))
            if l[j] == min(l[j - K:j + K + 1]):
                self.piv_lo.append((j + K, j, l[j]))
        self._ph_conf = [x[0] for x in self.piv_hi]
        self._pl_conf = [x[0] for x in self.piv_lo]

    # ------------------------------------------------------------ 보조
    def pivots(self, i, back, kind):
        lst, conf = (self.piv_hi, self._ph_conf) if kind == "hi" else (self.piv_lo, self._pl_conf)
        b = bisect.bisect_right(conf, i)
        return [p for _, j, p in lst[:b] if j >= i - back]

    def ready(self, i):
        return i >= 400 and self.ema1h[i] is not None and self.atr[i] > 0

    # ------------------------------------------------------------ 매매 계획
    def plans(self, i, side, cfg, entry=None):
        """손절 폭·익절 목표를 달리한 계획 후보들 (같은 자리라도 손절 폭에 따라 기대값이 달라짐)"""
        out, seen = [], set()
        for sa, rr in cfg.get("plan_variants", [[None, None]]):
            pl = self.plan(i, side, cfg, entry, stop_atr=sa, rr=rr)
            if not pl:
                continue
            key = (round(pl["sl"], 1), round(pl["tp1"], 1))
            if key in seen:
                continue
            seen.add(key)
            pl["variant"] = len(out)
            out.append(pl)
        return out

    def plan(self, i, side, cfg, entry=None, stop_atr=None, rr=None):
        """구조 기반 손절/익절. 반환 dict 또는 None.
        entry: 지금 가격(봉 중간 갱신용). 없으면 i번 봉 종가.
        stop_atr: 손절을 구조 대신 'ATR × 이 값'으로. rr: 익절1을 구조 대신 이 손익비로."""
        sgn = 1 if side == "long" else -1
        entry = entry or self.c[i]
        a = self.atr[i]
        buf = max(0.2 * a, entry * 0.0005)
        cands = []
        if side == "long":
            for p in self.pivots(i, 96, "lo"):
                if p < entry:
                    cands.append((p - buf, "최근 스윙 저점 아래"))
            cands.append((min(self.l[i - 11:i + 1]) - buf, "최근 3시간 저점 아래"))
        else:
            for p in self.pivots(i, 96, "hi"):
                if p > entry:
                    cands.append((p + buf, "최근 스윙 고점 위"))
            cands.append((max(self.h[i - 11:i + 1]) + buf, "최근 3시간 고점 위"))
        lo_d, hi_d = cfg["sl_min_atr"] * a, cfg["sl_max_atr"] * a
        valid = [(sl, w) for sl, w in cands if sgn * (entry - sl) > 0 and lo_d <= abs(entry - sl) <= hi_d]
        if stop_atr:
            sl, why = entry - sgn * stop_atr * a, f"변동성(ATR)의 {stop_atr:g}배"
        elif valid:
            sl, why = min(valid, key=lambda z: abs(entry - z[0]))
        else:
            sl, why = entry - sgn * cfg["sl_default_atr"] * a, "가까운 구조가 없어 변동성(ATR) 기준"
        # 라운드넘버(500달러) 바로 안쪽 손절은 바깥으로 (손절 사냥 회피)
        rn = 500.0
        if side == "long":
            r = math.floor(sl / rn) * rn
            if 0 < sl - r < 0.15 * a:
                sl = r - entry * 0.0003
                why += ", 라운드넘버 아래로 조정"
        else:
            r = math.ceil(sl / rn) * rn
            if 0 < r - sl < 0.15 * a:
                sl = r + entry * 0.0003
                why += ", 라운드넘버 위로 조정"
        # 안전장치: 수수료가 손실 1R의 일정 비율(max_cost_r)을 넘지 않을 만큼은 손절을 띄움
        min_d = entry * cfg["fee_slip_pct"] / 100 / cfg.get("max_cost_r", 0.25)
        if abs(entry - sl) < min_d:
            sl = entry - sgn * min_d
            why += ", 수수료 대비 최소 폭으로 넓힘"
        risk = abs(entry - sl)
        if risk <= 0 or risk > cfg.get("max_stop_atr", 4.0) * a:
            return None
        # 익절1: 1.2R~3R 사이 첫 반대 구조 앞, 없으면 1.6R
        lv = self.pivots(i, 192, "hi" if side == "long" else "lo")
        lv = sorted({p for p in lv if sgn * (p - entry) > 0}, key=lambda p: sgn * (p - entry))
        tp1, tp1w = None, None
        if rr:
            tp1, tp1w = entry + sgn * rr * risk, f"{rr:g}R 목표"
            block = [p for p in lv if 0 < sgn * (p - entry) < rr * risk]
            if block:
                tp1w += ", 앞에 " + ("저항" if side == "long" else "지지") + " 있음"
        for p in ([] if rr else lv):
            cand = p - sgn * 0.1 * risk
            d = sgn * (cand - entry) / risk
            if 1.2 <= d <= 3.0:
                tp1, tp1w = cand, "다음 " + ("저항" if side == "long" else "지지") + " 바로 앞"
                break
        if tp1 is None:
            tp1, tp1w = entry + sgn * 1.6 * risk, "가까운 구조 없음"
        rr1 = sgn * (tp1 - entry) / risk
        tp2 = entry + sgn * max(2.5, rr1 + 1.0) * risk
        tp2w = "추세 연장 목표"
        for p in lv:
            d = sgn * (p - entry) / risk
            if d > rr1 + 1.0 and d <= 4.0:
                tp2, tp2w = p - sgn * 0.1 * risk, "그다음 구조 앞"
                break
        stop_pct = risk / entry * 100
        return {"side": side, "entry": entry, "sl": sl, "sl_why": why, "tp1": tp1, "tp1_why": tp1w,
                "tp2": tp2, "tp2_why": tp2w, "rr1": rr1, "rr2": sgn * (tp2 - entry) / risk,
                "risk": risk, "stop_pct": stop_pct,
                "cost_r": cfg["fee_slip_pct"] / stop_pct, "atr": a}

    # ------------------------------------------------------------ 요인
    def features(self, i, side, pl):
        """반환: (feats dict, ctx dict). 값이 없는 요인은 넣지 않음(=0, 중립)."""
        s = 1 if side == "long" else -1
        T = self.close_ts[i]
        c, a = self.c[i], self.atr[i]
        vol = max(self.vol[i], 1e-5)
        f, ctx = {}, {}
        f["ln_rr"] = math.log(max(pl["rr1"], 0.2))
        f["is_long"] = 1.0 if side == "long" else 0.0
        # 추세
        if i >= 384:
            z = math.log(c / self.c[i - 384]) / (vol * math.sqrt(384))
            f["tsmom"] = s * clip(z)
            ctx["ret4d"] = (c / self.c[i - 384] - 1) * 100
        if self.ema1h[i] and self.atr1h[i]:
            f["trend1h"] = s * clip((c - self.ema1h[i]) / self.atr1h[i] / 2)
        dstart = T - (T % H24)
        k0 = i - int((T - dstart) // M15) + 1     # 오늘(UTC) 첫 봉
        if i - k0 >= 3 and k0 > 0:
            r = math.log(c / self.o[k0])
            f["intraday"] = s * clip(r / (vol * math.sqrt(i - k0 + 1)))
        hi80 = max(self.h[i - 80:i])
        lo80 = min(self.l[i - 80:i])
        if hi80 > lo80:
            f["breakout"] = s * clip((c - (hi80 + lo80) / 2) / ((hi80 - lo80) / 2), -2, 2)
        # 반전·과잉반응
        f["rev15"] = s * clip(self.ret[i] / vol)
        mv = math.log(c / self.c[i - 4]) / (vol * 2)
        f["move1h"] = s * clip(mv)
        ctx["move1h_z"] = mv
        f["rsi"] = s * clip((self.rsi[i] - 50) / 15)
        ctx["rsi"] = self.rsi[i]
        if self.vavg[i] > 0 and self.v[i] > 0:
            rv = math.log(self.v[i] / self.vavg[i])
            ctx["relvol"] = math.exp(rv)
            f["volspike"] = s * clip(max(0.0, rv) * (1 if self.ret[i] > 0 else -1), -2, 2)
        step = 1000.0
        pe = pl["entry"]
        rnd = math.ceil(pe / step) * step if side == "long" else math.floor(pe / step) * step
        if rnd == pe:
            rnd += s * step
        dist = abs(rnd - pe) / a
        f["round_ahead"] = max(0.0, 1 - dist / 1.5)   # 이미 '불리한 쪽' 값(0~1)
        ctx["round_level"] = rnd
        f["atr_pct"] = clip((a / c * 100) / 0.25 - 1)
        f["stop_atr"] = clip(math.log(max(pl["risk"] / a, 0.1) / 1.5) / 0.5)
        ctx["stop_atr"] = pl["risk"] / a
        ctx["atr_pct"] = a / c * 100
        dt = datetime.fromtimestamp(T / 1000, timezone.utc)
        f["weekend"] = 1.0 if dt.weekday() >= 5 else 0.0
        mins = dt.hour * 60 + dt.minute
        f["us_session"] = 1.0 if 13 * 60 + 30 <= mins <= 20 * 60 else 0.0

        # 파생상품
        fr = self.S["funding"].at(T, max_age=9 * H1)
        if fr:
            f["funding"] = s * clip(fr[1] / 0.01)
            ctx["funding"] = fr[1]
        o1 = self.S["oi"].at(T, max_age=2 * H1)
        o0 = self.S["oi"].at(T - H1, max_age=2 * H1)
        pchg = (c / self.c[i - 4] - 1) * 100
        if o1 and o0 and o0[1] > 0 and o1[0] > o0[0]:
            oichg = (o1[1] / o0[1] - 1) * 100
            ctx["oi_chg_1h"] = oichg
            f["oi_flow"] = s * clip(oichg / 0.5 * (1 if pchg >= 0 else -1))
            against = max(0.0, -s * mv)
            f["flush"] = clip(max(0.0, -oichg / 1.0) * against, 0, 3)
        tk = self.S["taker"].window(T - H1, T)
        if tk:
            sell = sum(r[1] for r in tk)
            buy = sum(r[2] for r in tk)
            if buy + sell > 0:
                ratio = buy / (buy + sell)
                ctx["taker_buy"] = ratio
                f["taker"] = s * clip((ratio - 0.5) / 0.05)
        lr = self.S["ls"].at(T, max_age=2 * H1)
        if lr and lr[1] > 0:
            ctx["ls_ratio"] = lr[1]
            f["ls_crowd"] = s * clip(math.log(lr[1]) / 0.4)
        fg = self.S["fg"].at(T, max_age=2 * H24)
        if fg:
            ctx["fear_greed"] = fg[1]
            f["fear_greed"] = s * clip((fg[1] - 50) / 25)
        # 거시: 24시간 변화
        for key, scale, sign_ in (("dxy", 0.4, -1), ("nasdaq", 1.0, 1), ("us10y", 0.08, -1)):
            x1 = self.S[key].at(T, max_age=72 * H1)
            x0 = self.S[key].at(T - H24, max_age=96 * H1)
            if x1 and x0 and x0[1] > 0:
                if key == "us10y":
                    chg = x1[1] - x0[1]          # %p
                    ctx["us10y_bp"] = chg * 100
                else:
                    chg = (x1[1] / x0[1] - 1) * 100
                    ctx[key + "_chg"] = chg
                f[key] = s * clip(sign_ * chg / scale)
        # 일정
        if self.events:
            ev = [(t, ttl) for t, ttl in self.events if T - 30 * 60000 <= t <= T + 2 * H1]
            f["event_near"] = 1.0 if ev else 0.0
            ctx["events"] = ev
        # 뉴스
        ns = news_state(self.news, T) if self.news else None
        if ns:
            f["news_tone"] = s * ns["tone"]
            f["news_shock"] = ns["shock"]
            ctx["news"] = ns
        return f, ctx

    # ------------------------------------------------------------ 결과 채점
    def outcome(self, i, pl, horizon):
        """3중 장벽: 익절1 먼저=1, 손절 먼저=0, 시간 초과=0(평가손익 R은 기록).
        같은 봉에서 둘 다 닿으면 손절로 봄(보수적). 데이터 부족이면 None."""
        if i + horizon >= self.n:
            return None
        s = 1 if pl["side"] == "long" else -1
        for j in range(i + 1, i + horizon + 1):
            hit_sl = self.l[j] <= pl["sl"] if s > 0 else self.h[j] >= pl["sl"]
            hit_tp = self.h[j] >= pl["tp1"] if s > 0 else self.l[j] <= pl["tp1"]
            if hit_sl:
                return 0, -1.0 - pl["cost_r"], j - i
            if hit_tp:
                return 1, pl["rr1"] - pl["cost_r"], j - i
        r = s * (self.c[i + horizon] - pl["entry"]) / pl["risk"]
        return 0, r - pl["cost_r"], horizon
