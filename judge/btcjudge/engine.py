# -*- coding: utf-8 -*-
"""판단·기록·재학습 흐름"""
import json
import math
import os
import time
from datetime import datetime, timezone, timedelta

from . import data as D
from . import model as M
from .features import Market, M15, H1, H24
from .knowledge import FACTOR_KEYS, FACTOR_INFO

KST = timezone(timedelta(hours=9))

DEFAULT_CFG = {
    # 위험 관리
    "risk_pct": 1.0,          # 1회 최대 손실(자본 대비 %, 수수료 포함). 켈리로 줄어들 수는 있어도 넘지 않음
    "kelly_frac": 0.25,       # 분수 켈리 비율
    "max_leverage": 10,
    "max_margin_pct": 35.0,
    "fee_slip_pct": 0.06,     # 왕복 수수료+슬리피지(%): OKX VIP2 지정가 진입 0.015 + 손절 시장가 0.036 + 슬리피지 약 0.01
    "mmr_pct": 0.5,
    # 계획
    "sl_min_atr": 0.8, "sl_max_atr": 2.5, "sl_default_atr": 1.2,
    "horizon_bars": 24,       # 결과 채점 기간 (15분봉 24개 = 6시간)
    # 알림 기준
    "ev_min_default": 0.10,   # 기대값(R) 기본 기준. 기록으로 자동 조정됨
    "ev_min_lo": 0.05, "ev_min_hi": 0.30,
    "ev_min_fixed": None,     # 숫자를 넣으면 자동 조정 대신 이 값 고정
    "p_min": 0.30,
    "min_atr_pct": 0.10,      # 변동성이 이보다 작으면 수수료에 불리 -> 알림 안 함
    "cooldown_min": 60,
    "max_alerts_day": 4,      # 과잉매매 방지
    "event_blackout_before_min": 15, "event_blackout_after_min": 45,
    # 학습
    "retrain_hour_kst": 6,
    "halflife_days": 365,
    "max_step": 0.10,         # 하루 가중치 변화 상한
    "min_samples": 300,
    # 기타
    "allow_short": True,
    "weekly_report": True,
    "email_alerts": False,    # True면 알림·재학습·주간 성적표를 메일로도 보냄
    "web_host": "127.0.0.1",  # 다른 기기(휴대폰)에서 보려면 "0.0.0.0" (같은 와이파이 안에서만)
    "web_port": 8765,
    "auto_update": True,
    # 계획 후보: [손절 ATR 배수(None=가격 구조), 익절1 손익비(None=구조 또는 1.6R)]
    "plan_variants": [[None, None], [None, 2.2], [1.5, None], [1.5, 2.2], [2.2, None], [2.2, 2.5]],
    "max_cost_r": 0.25,       # 안전장치: 수수료가 1R의 25%를 넘지 않게 손절을 띄움
    "max_stop_atr": 4.0,      # 이보다 넓은 손절 계획은 버림
    "ev_min_lite": 0.03,      # 알림 기준엔 못 미쳐도 이 이상이면 '가볍게(크기 절반)'
    "daily_loss_r": -2.0,     # 오늘(한국 시각) 알림·가벼운 진입 결과 합이 이 R 이하면 내일까지 쉬기
    "loss_streak_rest": 3,    # 연속 손실 이만큼이면
    "rest_hours": 3,          # 마지막 손실 뒤 이 시간 쉬기      # btc-chart 저장소(judge/)에서 새 버전을 30분마다 확인해 스스로 바꿈
    "db": "judge.db",
}

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_cfg():
    cfg = dict(DEFAULT_CFG)
    p = os.path.join(HERE, "config.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            user = json.load(f)
        # 한 번만: 처음 설치 때 들어간 옛 기본 수수료 0.10%를 사용자 수수료 등급(VIP2, 지정가 진입) 값으로
        if user.get("fee_slip_pct") == 0.10 and not user.get("_fee_migrated"):
            user["fee_slip_pct"] = DEFAULT_CFG["fee_slip_pct"]
            user["_fee_migrated"] = True
            user["_fee_slip_pct"] = ("왕복 수수료+슬리피지(%). OKX VIP2 기준: 지정가 진입 0.015 + 손절 시장가 0.036 + 슬리피지 약 0.01."
                                     " 시장가로 들어가면 0.08~0.10으로 올려 주세요.")
            try:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(user, f, ensure_ascii=False, indent=2)
            except OSError:
                pass
        cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
    return cfg


def kst(ms):
    return datetime.fromtimestamp(ms / 1000, KST)


# ---------------------------------------------------------------- 데이터 묶음
def fetch_live():
    health = {}

    def grab(name, fn, *a):
        try:
            v = fn(*a)
        except Exception as e:  # noqa
            v = None
            health[name] = f"실패({str(e)[:60]})"
            return v
        if not v:
            health[name] = "비어 있음"
        return v

    m15 = D.okx_candles("15m", 600)
    series = {
        "funding": grab("펀딩비", D.okx_funding_history, 1) or [],
        "oi": grab("미결제약정", D.okx_oi, "5m") or [],
        "taker": grab("시장가 체결", D.okx_taker, "5m") or [],
        "ls": grab("롱숏 계정비", D.okx_ls, "5m") or [],
        "fg": grab("공포탐욕지수", D.fear_greed, 3) or [],
    }
    for k, sym in D.YAHOO.items():
        series[k] = grab({"dxy": "달러인덱스", "nasdaq": "나스닥 선물", "us10y": "미 10년물"}[k],
                         D.yahoo_hourly, sym, "5d") or []
    events = grab("경제 일정", D.econ_calendar) or []
    news = grab("뉴스", D.news) or []
    return Market(m15, series, events, news), health


def fetch_history(days, progress=True):
    n = int(days * 96) + 420
    if progress:
        print(f"15분봉 {n:,}개 받는 중 (OKX)...", flush=True)
    m15 = D.okx_candles("15m", n, progress=progress)
    if progress:
        print("펀딩비·미결제약정·시장가 체결·롱숏비·공포탐욕·거시 지표 받는 중...", flush=True)
    rng = "2y" if days > 330 else "1y"
    series = {
        "funding": D.okx_funding_history(max_pages=int(days * 3 / 100) + 2),
        "oi": D.okx_oi_hist("1H", max_pages=int(days * 24 / 100) + 2),
        "taker": D.okx_taker_hist("1H", max_pages=int(days * 24 / 100) + 2),
        "ls": D.okx_ls_hist("1H", max_pages=int(days * 24 / 100) + 2),
        "fg": D.fear_greed(0),
    }
    for k, sym in D.YAHOO.items():
        series[k] = D.yahoo_hourly(sym, rng)
    if progress:
        for k, v in series.items():
            if v:
                print(f"  {k}: {len(v):,}개, {kst(v[0][0]):%Y-%m-%d}부터")
            else:
                print(f"  {k}: 없음 (이 요인은 연구 근거 값으로만 판단)")
    return Market(m15, series)


# ---------------------------------------------------------------- 표본 만들기
def build_samples(mk, cfg, src="boot", hourly=True, start=400):
    H = cfg["horizon_bars"]
    rows = []
    for i in range(start, mk.n - H):
        if hourly and mk.close_ts[i] % H1 != 0:
            continue
        if not mk.ready(i):
            continue
        for side in ("long", "short"):
            for k, pl in enumerate(mk.plans(i, side, cfg)):
                fe, _ = mk.features(i, side, pl)
                oc = mk.outcome(i, pl, H)
                if oc is None:
                    continue
                rows.append({"t": mk.close_ts[i], "side": side, "src": src if k == 0 else f"{src}{k}",
                             "feats": fe, "plan": slim(pl), "label": oc[0], "r_net": oc[1], "bars": oc[2]})
    return rows


def slim(pl):
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in pl.items()}


# ---------------------------------------------------------------- 학습
def design(rows, cfg, now_ms):
    X, y, w, extra = [], [], [], []
    hl = cfg["halflife_days"] * H24
    overlap = 1.0 / max(1.0, cfg["horizon_bars"] / 4.0)   # 1시간 간격 표본, 6시간 결과 -> 1/6
    nvar = {}
    for r in rows:                                         # 같은 자리의 계획 후보 여러 개는 합쳐서 한 번 무게
        nvar[(r["t"], r["side"])] = nvar.get((r["t"], r["side"]), 0) + 1
    for r in rows:
        X.append(M.vec(r["feats"]))
        y.append(int(r["label"]))
        age = max(0, now_ms - r["t"])
        w.append(overlap * 0.5 ** (age / hl) / nvar[(r["t"], r["side"])])
        extra.append((r["plan"]["rr1"], r["plan"]["cost_r"], r["r_net"]))
    return X, y, w, extra


def retrain(store, cfg, first=False, verbose=True):
    rows = store.labeled(hourly_only=True)
    if len(rows) < cfg["min_samples"]:
        msg = f"기록 {len(rows)}건 — 재학습하려면 {cfg['min_samples']}건 이상 필요"
        if verbose:
            print(msg)
        return {"skipped": msg}
    now = int(time.time() * 1000)
    X, y, w, ex = design(rows, cfg, now)
    ts = [r["t"] for r in rows]
    cut_t = ts[int(len(ts) * 0.75)]
    gap = cfg["horizon_bars"] * M15
    tr = [k for k, t in enumerate(ts) if t < cut_t - gap]
    va = [k for k, t in enumerate(ts) if t >= cut_t]
    mu, sd = M.prior_vec()
    cur = store.current_model()
    inc = M.pad(cur["weights"]) if cur and not first else mu
    sub = lambda idx, arr: [arr[k] for k in idx]  # noqa
    cand = M.fit(sub(tr, X), sub(tr, y), sub(tr, w), mu, sd, init=inc)
    Xv, yv = sub(va, X), sub(va, y)
    m_c, m_i, m_p = M.metrics(cand, Xv, yv), M.metrics(inc, Xv, yv), M.metrics(mu, Xv, yv)
    accept = m_c["logloss"] < m_i["logloss"] - 1e-4
    if accept:
        full = M.fit(X, y, w, mu, sd, init=cand)
        if not first and cur:
            ms = cfg["max_step"]
            full = [i_ + max(-ms, min(ms, f_ - i_)) for f_, i_ in zip(full, inc)]
        new_b, judge_b = full, cand
    else:
        new_b, judge_b = inc, inc
    thr_rows = [(X[k], ex[k][0], ex[k][1], ex[k][2]) for k in va]
    ev_min, table, found = M.tune_threshold(judge_b, thr_rows, cfg["ev_min_default"],
                                            cfg["ev_min_lo"], cfg["ev_min_hi"])
    n_live = sum(1 for r in rows if r["src"] == "live")   # 실제로 고른 계획만 셈
    metrics = {"val_cand": m_c, "val_inc": m_i, "val_prior": m_p, "n": len(rows), "n_live": n_live,
               "n_train": len(tr), "n_val": len(va),
               "val_from": cut_t, "thr_table": table, "thr_found": found,
               "calib": M.calibration(judge_b, Xv, yv),
               "val_alerts": _val_alerts(judge_b, thr_rows, ev_min)}
    note = ("채택: 최근 검증 구간에서 더 정확" if accept else
            "보류: 최근 검증 구간에서 기존보다 낫지 않아 그대로 유지")
    ver = store.save_model(new_b, metrics, ev_min, True, note if (accept or cur) else note + " (연구 근거 값 사용)")
    store.put("last_retrain", datetime.now(KST).strftime("%Y-%m-%d"))
    if verbose:
        print_train_report(metrics, accept, ev_min, ver, inc, new_b, first)
    return {"ver": ver, "accept": accept, "metrics": metrics, "ev_min": ev_min,
            "old": inc, "new": new_b}


def _val_alerts(b, rows, th):
    rs = [r for x, rr, c, r in rows if M.ev_of(M.predict(b, x), rr, c) >= th]
    allr = [r for _, _, _, r in rows]
    out = {"n": len(rs), "avg_r": (sum(rs) / len(rs)) if rs else None,
           "win": (sum(1 for r in rs if r > 0) / len(rs)) if rs else None,
           "all_avg_r": sum(allr) / len(allr) if allr else None}
    if len(rs) >= 2:
        m = out["avg_r"]
        sdv = math.sqrt(sum((r - m) ** 2 for r in rs) / (len(rs) - 1))
        out["ci95"] = (m - 1.96 * sdv / math.sqrt(len(rs)), m + 1.96 * sdv / math.sqrt(len(rs)))
    return out


def print_train_report(m, accept, ev_min, ver, old, new, first):
    vc, vi, vp = m["val_cand"], m["val_inc"], m["val_prior"]
    print("\n=== 학습 결과 (모델 v%d) ===" % ver)
    print(f"기록 {m['n']:,}건 (실시간 {m['n_live']:,}) · 학습 {m['n_train']:,} / 검증 {m['n_val']:,}"
          f" (검증 = {kst(m['val_from']):%Y-%m-%d} 이후, 학습에 안 쓴 기간)")
    print(f"검증 로그손실(낮을수록 좋음): 새 모델 {vc['logloss']:.4f} · 기존 {vi['logloss']:.4f}"
          f" · 연구근거만 {vp['logloss']:.4f}")
    a = vc.get("auc")
    print(f"검증 AUC(0.5=동전 던지기): 새 모델 {a:.3f}" if a else "AUC 계산 불가")
    print("→ " + ("새 모델 채택" if accept else "기존 유지 (새 모델이 검증에서 낫지 않음)"))
    va = m["val_alerts"]
    if va["n"]:
        ci = va.get("ci95")
        print(f"검증 구간에서 EV≥{ev_min:.2f}R 자리만 골랐다면: {va['n']}번, 평균 {va['avg_r']:+.3f}R"
              + (f" (95% 범위 {ci[0]:+.2f}~{ci[1]:+.2f})" if ci else "")
              + f", 아무 때나 들어간 평균 {va['all_avg_r']:+.3f}R")
    else:
        print(f"검증 구간에서 EV≥{ev_min:.2f}R 자리가 없었어요.")
    if not m["thr_found"]:
        print("※ 검증 구간에서 30번 이상 거래하면서 수익이 난 기준이 없었어요. 알림 기준을 최고치로 올려 둡니다.")
    print("가중치 변화 (출발점 → 지금, 큰 순):")
    diffs = sorted(range(1, len(new)), key=lambda k: -abs(new[k] - old[k]))[:8]
    for k in diffs:
        key = M.KEYS[k]
        print(f"  {FACTOR_INFO[key]['name']:<22} {old[k]:+.3f} → {new[k]:+.3f}")


def model_weights(store):
    cur = store.current_model()
    if cur:
        cur["weights"] = M.pad(cur["weights"])
        return cur["weights"], cur
    mu, _ = M.prior_vec()
    return mu, {"ver": 0, "ev_min": None, "metrics": {}, "created": None}


# ---------------------------------------------------------------- 비슷한 과거 사례
class Similar:
    def __init__(self, store, weights, limit=20000):
        self.rows = store.labeled(hourly_only=True, limit=limit)
        self.keys = [k for k in FACTOR_KEYS if k not in ("ln_rr", "is_long")]
        idx = {k: i + 1 for i, k in enumerate(FACTOR_KEYS)}
        self.wt = [max(0.02, abs(weights[idx[k]])) for k in self.keys]
        self.vecs = [[r["feats"].get(k, 0.0) * w for k, w in zip(self.keys, self.wt)] for r in self.rows]

    def query(self, feats, k=40):
        if len(self.rows) < 200:
            return None
        q = [feats.get(kk, 0.0) * w for kk, w in zip(self.keys, self.wt)]
        d = sorted(((sum((a - b) ** 2 for a, b in zip(q, v)), i) for i, v in enumerate(self.vecs)))[:k]
        sel = [self.rows[i] for _, i in d]
        wins = sum(r["label"] for r in sel)
        base = sum(1 / (1 + r["plan"]["rr1"]) for r in sel) / len(sel)
        return {"n": len(sel), "wins": wins, "win_rate": wins / len(sel),
                "avg_r": sum(r["r_net"] for r in sel) / len(sel), "base": base,
                "first": min(r["t"] for r in sel), "last": max(r["t"] for r in sel)}


# ---------------------------------------------------------------- 크기 계산
def sizing(pl, p, cfg, mult=1.0):
    rr_net = (pl["rr1"] - pl["cost_r"]) / (1 + pl["cost_r"])
    kelly = p - (1 - p) / rr_net if rr_net > 0 else -1
    risk = min(cfg["risk_pct"], cfg["kelly_frac"] * kelly * 100) * mult
    if risk <= 0.05:
        return None
    stop_pct = pl["stop_pct"]
    loss_pct = stop_pct + cfg["fee_slip_pct"]
    notional = risk / loss_pct * 100

    def liq_ok(L):
        return (100.0 / L - cfg["mmr_pct"]) >= 2.0 * stop_pct
    lev = min(max(1, math.ceil(notional / cfg["max_margin_pct"])), cfg["max_leverage"])
    while lev > 1 and not liq_ok(lev):
        lev -= 1
    margin = notional / lev
    capped = False
    if margin > cfg["max_margin_pct"]:
        margin = cfg["max_margin_pct"]
        notional = margin * lev
        capped = True
    return {"risk_pct": notional * loss_pct / 100, "kelly_pct": kelly * 100, "lev": lev,
            "margin_pct": margin, "notional_pct": notional, "liq_dist_pct": 100.0 / lev - cfg["mmr_pct"],
            "capped": capped, "mult": mult}


# ---------------------------------------------------------------- 판단
def judge_side(mk, i, side, cfg, b, entry=None):
    """손절 폭을 달리한 계획 후보를 모두 평가해 기대값이 가장 높은 것을 고름"""
    cands = []
    for pl in mk.plans(i, side, cfg, entry):
        r = _judge_plan(mk, i, side, pl, b)
        cands.append(r)
    if not cands:
        return None
    cands.sort(key=lambda r: -r["ev"])
    best = cands[0]
    best["alts"] = cands[1:]
    return best


def _judge_plan(mk, i, side, pl, b):
    fe, ctx = mk.features(i, side, pl)
    x = M.vec(fe)
    z = M.dot(b, x)
    p = M.sigmoid(z)
    contrib = []
    for k, key in enumerate(FACTOR_KEYS, start=1):
        if key in ("ln_rr", "is_long") or x[k] == 0:
            continue
        dp = p - M.sigmoid(z - b[k] * x[k])
        contrib.append((key, dp, x[k], b[k]))
    contrib.sort(key=lambda c: -abs(c[1]))
    kb = {k: j for j, k in enumerate(M.KEYS)}
    p_struct = M.sigmoid(b[0] + b[kb["ln_rr"]] * fe["ln_rr"] + b[kb["is_long"]] * fe["is_long"])
    return {"side": side, "plan": pl, "feats": fe, "ctx": ctx, "p": p, "p_rw": 1 / (1 + pl["rr1"]),
            "p_struct": p_struct, "ev": M.ev_of(p, pl["rr1"], pl["cost_r"]), "contrib": contrib}


def psych_checks(store, res, cfg, now_ms):
    """행동재무학: 판단하는 '사람' 쪽 편향 점검. (경고 목록, 위험 배수)"""
    notes, mult = [], 1.0
    al = store.alerts(since=now_ms - 7 * H24)
    done = [a for a in al if a["label"] in (0, 1)]
    streak = 0
    for a in reversed(done):
        if a["r_net"] is not None and a["r_net"] < 0:
            streak += 1
        else:
            break
    if streak >= 2:
        mult *= 0.5
        notes.append(f"최근 알림 {streak}번 연속 손실 뒤예요. 이럴 때는 손실을 빨리 만회하고 싶어져 크기를 키우기 쉬워요"
                     " (손실회피·본전 심리, Kahneman & Tversky 1979; Thaler & Johnson 1990). 그래서 권장 크기를 절반으로 줄였어요.")
    if done and done[-1]["r_net"] and done[-1]["r_net"] >= 2:
        notes.append("직전 알림이 큰 수익이었어요. 이익을 '공짜 돈'처럼 여겨 위험을 키우기 쉬운 때라(하우스머니 효과), 크기는 평소대로 두는 게 좋아요.")
    took = [a for a in al if a["took"] == "took" and a["t"] >= now_ms - H24]
    if len(took) >= 3:
        notes.append(f"지난 24시간 직접 진입한 기록이 {len(took)}번이에요. 매매가 잦을수록 수익률이 낮아진다는 연구가 많아요 (Barber & Odean 2000).")
    s = 1 if res["side"] == "long" else -1
    mv = res["ctx"].get("move1h_z", 0)
    if s * mv > 2:
        notes.append("이미 1시간 동안 크게 움직인 뒤 따라가는 자리예요. 눈에 띄는 움직임에 끌려 들어가는 건 대표적인 편향이에요"
                     " (관심 쏠림, Barber & Odean 2008). 지정가로 되돌림을 기다리는 쪽을 권해요.")
    fg = res["ctx"].get("fear_greed")
    if fg is not None and ((s > 0 and fg >= 75) or (s < 0 and fg <= 25)):
        notes.append(f"공포·탐욕 지수 {fg:.0f}로 군중과 같은 방향이에요. 군중 쏠림 때는 반대로 크게 흔들릴 수 있어요.")
    if res["ctx"].get("events"):
        notes.append("2시간 안에 주요 미국 지표·FOMC 일정이 있어요. 발표 직후엔 양쪽으로 크게 흔들어요.")
    return notes, mult


def label_pending(store, mk, cfg):
    H = cfg["horizon_bars"]
    pos = {t: i for i, t in enumerate(mk.close_ts)}
    first_t = mk.close_ts[0]
    n = 0
    for r in store.pending("live"):
        i = pos.get(r["t"])
        if i is None:
            if r["t"] < first_t:
                store.set_label(r["id"], -1, None, None)
            continue
        oc = mk.outcome(i, r["plan"], H)
        if oc is None:
            continue
        store.set_label(r["id"], oc[0], oc[1], oc[2])
        n += 1
    store.commit()
    return n


def guard_reasons(store, mk, i, best, cfg, now_ms, ev_min):
    """들어가면 안 되는 이유(안전장치). 기대값 기준과 알림 횟수 제한은 따로(tier, alert_gate)"""
    why = []
    T = mk.close_ts[i]
    if best["p"] < cfg["p_min"]:
        why.append(f"익절 확률 {best['p']*100:.0f}% < {cfg['p_min']*100:.0f}%")
    if best["ctx"].get("atr_pct", 1) < cfg["min_atr_pct"]:
        why.append("변동성이 너무 작아 수수료에 불리")
    for t, ttl in mk.events:
        if T - cfg["event_blackout_after_min"] * 60000 <= t <= T + cfg["event_blackout_before_min"] * 60000:
            why.append(f"지표 발표 직전·직후({ttl})")
    rest = risk_rest(store, cfg, now_ms)
    if rest:
        why.append(rest)
    if not cfg["allow_short"] and best["side"] == "short":
        why.append("숏 알림 꺼 둠")
    if now_ms - T > 40 * 60000:
        why.append("데이터가 늦음(최근 봉이 40분 넘게 지남)")
    return why


def _res_r(a):
    if a["my_r"] is not None:
        return a["my_r"]
    if a["label"] not in (0, 1) or a["r_net"] is None:
        return None
    return a["r_net"] * (0.5 if a["level"] == 2 else 1.0)    # 가벼운 진입은 크기 절반


def risk_rest(store, cfg, now_ms):
    """안전장치: 하루 손실 한도, 연속 손실 뒤 쉬기"""
    kst_mid = int((now_ms + 9 * 3600000) // H24 * H24 - 9 * 3600000)
    al = store.alerts(since=now_ms - 3 * H24, level=0)
    today = [r for r in (_res_r(a) for a in al if a["t"] >= kst_mid) if r is not None]
    if today and sum(today) <= cfg["daily_loss_r"]:
        return f"오늘 결과 합 {sum(today):+.1f}R — 하루 손실 한도({cfg['daily_loss_r']:+.0f}R), 내일 0시까지 쉬기"
    done = [(a["t"], _res_r(a)) for a in al if _res_r(a) is not None]
    streak, last_t = 0, None
    for t, r in reversed(done):
        if r < 0:
            streak += 1
            last_t = last_t or t
        else:
            break
    n, hrs = cfg["loss_streak_rest"], cfg["rest_hours"]
    if streak >= n and last_t and now_ms - last_t < hrs * H1:
        return f"{streak}연속 손실 — 마지막 손실 뒤 {hrs}시간 쉬기(감정 매매 방지)"
    return None


def alert_gate(store, side, cfg, now_ms, level):
    """알림(메일·기록) 횟수 제한. 화면 판단에는 영향 없음"""
    al = store.alerts(since=now_ms - H24, level=0)
    full = [a for a in al if a["level"] == 1]
    if level == 1 and len(full) >= cfg["max_alerts_day"]:
        return f"오늘 알림 {len(full)}번 — 하루 상한(과잉매매 방지)"
    if [a for a in al if a["side"] == side and a["t"] >= now_ms - cfg["cooldown_min"] * 60000]:
        return "같은 방향 재알림 대기"
    return None


SCHEMA = 2   # 계획·요인 계산 방식이 바뀌면 올림 -> 과거 표본을 다시 만듦 (2: 손절 폭 후보 여러 개 + 손절 폭 요인)

_SIM = {}

_LAST = {}   # 마지막 15분봉 판단 때 받은 시장 자료 (1분마다 현재가로 다시 계산할 때 씀)


def cycle(store, cfg, notify=None, dry=False, force_explain=False, verbose=True, live=False):
    """15분봉 마감마다 한 번(전체 자료를 받음). live=True면 1분마다:
    마지막 마감 봉의 요인은 그대로 두고, 진입가를 지금 가격으로 바꿔 계획·확률만 다시 계산(기록·알림 없음)."""
    now = int(time.time() * 1000)
    forming = None
    if live:
        if not _LAST:
            return None
        mk, health = _LAST["mk"], _LAST["health"]
        forming = D.okx_forming("15m")
        if forming["ts"] != mk.close_ts[-1]:
            return None          # 그사이 새 봉이 마감됨 -> 다음 전체 판단을 기다림
    else:
        mk, health = fetch_live()
        _LAST.update(mk=mk, health=health)
    labeled_n = 0 if live else label_pending(store, mk, cfg)
    i = mk.n - 1
    T = mk.close_ts[i]
    b, cur = model_weights(store)
    ev_min = cfg["ev_min_fixed"] if cfg.get("ev_min_fixed") is not None else (cur.get("ev_min") or cfg["ev_min_default"])
    entry = forming["c"] if forming else None
    res = [r for r in (judge_side(mk, i, s, cfg, b, entry) for s in ("long", "short")) if r]
    new = (store.get("last_T") != T) and not live
    if new:   # 고른 계획은 'live', 나머지 후보는 'live1'… (학습용)
        rows = []
        for r in res:
            for k, x in enumerate([r] + r.get("alts", [])):
                rows.append({"t": T, "side": r["side"], "src": "live" if k == 0 else f"live{k}",
                             "feats": x["feats"], "plan": slim(x["plan"]), "p": x["p"], "ev": x["ev"],
                             "model_ver": cur["ver"]})
        store.add_samples(rows)
        store.put("last_T", T)
    res.sort(key=lambda r: -r["ev"])
    best = res[0] if res else None
    out = {"T": T, "price": mk.c[i], "res": res, "alert": False, "health": health, "labeled": labeled_n}
    if not best:
        store.put("latest_view", {"T": T, "time": kst(T).strftime("%m/%d %H:%M"), "price": entry or mk.c[i],
                                  "updated": now, "alert": False, "views": [], "candles": [], "events": [],
                                  "note": "지금은 가까운 손절 자리를 잡을 수 없어 계획을 세우지 않았어요."})
        return out
    from .explain import build_view, view_text
    key = (cur.get("ver"), store.get("last_T"))
    if _SIM.get("key") != key:                 # 비슷한 과거 사례 표는 봉마다 한 번만 새로 읽음
        _SIM.update(key=key, obj=Similar(store, b))
    sim = _SIM["obj"]
    views = []
    for k, r in enumerate(res):
        blocks = guard_reasons(store, mk, i, r, cfg, now, ev_min)
        notes, mult = psych_checks(store, r, cfg, now)
        if r["ev"] >= ev_min:
            tier = "full"
        elif r["ev"] >= cfg["ev_min_lite"]:
            tier = "lite"
            mult *= 0.5
        else:
            tier = "wait"
            blocks.insert(0, f"기대값 {r['ev']:+.2f}R < 가벼운 진입 기준 {cfg['ev_min_lite']:.2f}R")
        size = sizing(r["plan"], r["p"], cfg, mult)
        if size is None and tier != "wait":
            blocks.append("켈리 기준으로 걸 만한 우위가 없음")
        if k > 0 and not blocks:
            blocks.append("반대 방향이 기대값이 더 높음")
        if blocks:
            tier = "wait"
        other = res[1 - k] if len(res) > 1 else None
        sid = store.sample_id(T, r["side"])
        views.append(build_view(r, other, cur, sim.query(r["feats"]), notes, health, cfg, size, ev_min,
                                sid, mk, blocks, tier))
    v = views[0]
    alert = False
    if new and v["tier"] in ("full", "lite"):
        lvl = 1 if v["tier"] == "full" else 2
        gate = alert_gate(store, v["side"], cfg, now, lvl)
        v["gate"] = gate
        if not gate and v["sid"]:
            store.set_alerted(v["sid"], lvl)
            alert = lvl == 1
    stamp = kst(T).strftime("%m/%d %H:%M")
    if verbose:
        line = " / ".join(f"{'롱' if r['side']=='long' else '숏'} {r['p']*100:.0f}% EV{r['ev']:+.2f}R" for r in res)
        print(f"{datetime.now(KST):%H:%M:%S} [{stamp} 봉{' +현재가' if live else ''}] {res[0]['plan']['entry']:,.1f} | {line} | "
              + ("알림!" if alert else {"full": "진입 고려", "lite": "가볍게(크기 절반)"}.get(v["tier"], "관망: " + "; ".join(v["blocks"][:2]))), flush=True)
    lo = max(0, mk.n - 96 + (1 if forming else 0))
    candles = [[mk.close_ts[j], round(mk.o[j], 1), round(mk.h[j], 1), round(mk.l[j], 1), round(mk.c[j], 1)]
               for j in range(lo, mk.n)]
    if forming:
        candles.append([forming["ts"] + M15, forming["o"], forming["h"], forming["l"], forming["c"]])
    store.put("latest_view", {
        "T": T, "time": stamp, "price": entry or mk.c[i], "updated": now, "alert": alert, "views": views,
        "live": bool(forming), "candles": candles, "events": v["events"]})
    store.put("latest_error", None)
    if alert or force_explain:
        subj, body = view_text(v)
        out.update(subject=subj, body=body)
        if alert:
            out["alert"] = True
            if notify and not dry:
                notify(subj, body)
    return out


def maybe_retrain(store, cfg, notify=None):
    now = datetime.now(KST)
    if now.hour < cfg["retrain_hour_kst"] or store.get("last_retrain") == now.strftime("%Y-%m-%d"):
        return None
    print(f"{now:%H:%M:%S} 하루 한 번 재학습 시작", flush=True)
    r = retrain(store, cfg)
    store.put("last_retrain", now.strftime("%Y-%m-%d"))   # 기록이 모자라 건너뛴 날도 하루 한 번만 시도
    if notify and r.get("ver"):
        from .explain import retrain_mail
        subj, body = retrain_mail(r, store)
        try:
            notify(subj, body)
        except Exception as e:  # noqa
            print("[메일 실패]", e)
    return r
