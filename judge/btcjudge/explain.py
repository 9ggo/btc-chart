# -*- coding: utf-8 -*-
"""사람이 읽는 설명 만들기 (메일 본문)"""
from datetime import datetime, timezone, timedelta

from .knowledge import FACTOR_INFO, REFS
from . import model as M

KST = timezone(timedelta(hours=9))

SHORT_REF = {
    "liu21": "Liu·Tsyvinski 2021", "moskowitz12": "Moskowitz 외 2012", "shen22": "Shen 외 2022",
    "kitron26": "Kitron·Wengrowicz 2026", "jegadeesh90": "Jegadeesh 1990", "debondt85": "De Bondt·Thaler 1985",
    "bis23": "BIS 2023 'Crypto carry'", "he22": "He 외 2022", "ofi": "Cont 외 2014",
    "urquhart17": "Urquhart 2017", "tk74": "Tversky·Kahneman 1974", "aysan19": "Aysan 외 2019",
    "corbet20": "Corbet 외 2020", "imf22": "IMF 2022", "fg": "업계 분석(근거 약함)",
    "shen19": "Shen 외 2019", "odean08": "Barber·Odean 2008", "eross19": "Eross 외 2019", "rw": "랜덤워크",
}


def kst(ms):
    return datetime.fromtimestamp(ms / 1000, KST)


def describe(key, x, ctx, side):
    """요인 값을 사람 말로"""
    up = side == "long"
    if key == "tsmom":
        return f"최근 4일 {ctx.get('ret4d', 0):+.1f}%"
    if key == "trend1h":
        return "1시간봉 EMA50 " + ("위" if (x > 0) == up else "아래")
    if key == "intraday":
        return "오늘(UTC 0시 이후) " + ("상승" if (x > 0) == up else "하락") + " 흐름"
    if key == "breakout":
        return "20시간 박스 " + ("상단 쪽/돌파" if (x > 0) == up else "하단 쪽/이탈")
    if key == "rev15":
        return "직전 15분봉이 " + ("같은" if x > 0 else "반대") + " 방향으로 마감"
    if key == "move1h":
        return f"1시간 움직임이 평소의 {abs(ctx.get('move1h_z', 0)):.1f}배 (" + ("같은" if x > 0 else "반대") + " 방향)"
    if key == "rsi":
        return f"RSI {ctx.get('rsi', 50):.0f}"
    if key == "volspike":
        return f"거래량 평소의 {ctx.get('relvol', 1):.1f}배"
    if key == "round_ahead":
        return f"{ctx.get('round_level', 0):,.0f}달러가 바로 앞"
    if key == "funding":
        return f"펀딩비 {ctx.get('funding', 0):+.4f}%"
    if key == "oi_flow":
        return f"미결제약정 1시간 {ctx.get('oi_chg_1h', 0):+.2f}%"
    if key == "flush":
        return f"미결제약정 {ctx.get('oi_chg_1h', 0):+.2f}% 급감 + 반대 방향 급변동"
    if key == "taker":
        return f"최근 1시간 시장가 매수 비중 {ctx.get('taker_buy', 0.5)*100:.0f}%"
    if key == "ls_crowd":
        return f"롱숏 계정비 {ctx.get('ls_ratio', 1):.2f}"
    if key == "fear_greed":
        return f"공포·탐욕 {ctx.get('fear_greed', 50):.0f}"
    if key == "dxy":
        return f"달러인덱스 24시간 {ctx.get('dxy_chg', 0):+.2f}%"
    if key == "nasdaq":
        return f"나스닥 선물 24시간 {ctx.get('nasdaq_chg', 0):+.2f}%"
    if key == "us10y":
        return f"미 10년물 24시간 {ctx.get('us10y_bp', 0):+.1f}bp"
    if key == "event_near":
        ev = ctx.get("events") or []
        return ", ".join(f"{kst(t):%H:%M} {ttl}" for t, ttl in ev[:2]) or "주요 일정 임박"
    if key == "news_tone":
        return "최근 3시간 뉴스가 평소보다 " + ("우호적" if (x > 0) == up else "비우호적")
    if key == "news_shock":
        return f"최근 3시간 충격성 헤드라인 {ctx.get('news', {}).get('shock3', 0)}건"
    if key == "atr_pct":
        return f"15분 ATR {ctx.get('atr_pct', 0):.2f}%"
    if key == "weekend":
        return "주말"
    if key == "us_session":
        return "미국 장중"
    if key == "stop_atr":
        return f"손절 폭이 15분 변동성(ATR)의 {ctx.get('stop_atr', 0):.1f}배"
    return f"{x:+.2f}"


def learned_tag(key, b):
    k = M.KEYS.index(key)
    pr = FACTOR_INFO[key]["prior"]
    w = b[k]
    if abs(w - pr) < 0.015:
        return ""
    if pr != 0 and (w > 0) != (pr > 0) and abs(w) > 0.01:
        return " (기록상 연구와 반대로 작동 중)"
    if abs(w) > abs(pr):
        return " (기록상 연구보다 강함)"
    return " (기록상 연구보다 약함)"


def factor_line(c, ctx, side, b):
    key, dp, x, w = c
    info = FACTOR_INFO[key]
    refs = ", ".join(SHORT_REF.get(r, r) for r in info["refs"][:2])
    return (f"{dp*100:+.1f}%p  {info['name']} — {describe(key, x, ctx, side)}. {info['why']}"
            + (f" [{refs}]" if refs else "") + learned_tag(key, b))


def model_line(cur):
    m = cur.get("metrics") or {}
    if not cur.get("ver"):
        return "모델: 아직 기록 학습 전(연구 근거 값만 사용). bootstrap을 돌리면 과거 기록으로 보정돼요."
    vc, vp = m.get("val_cand", {}), m.get("val_prior", {})
    s = f"모델 v{cur['ver']} · 학습 기록 {m.get('n', 0):,}건(실시간 {m.get('n_live', 0):,})"
    if vc.get("logloss") and vp.get("logloss"):
        imp = (vp["logloss"] - vc["logloss"]) / vp["logloss"] * 100
        s += (f" · 최근 검증에서 연구근거만 쓴 모델보다 오차 {imp:.1f}% 줄임" if imp >= 0
              else f" · 최근 검증에서 연구근거만 쓴 모델보다 오차 {-imp:.1f}% 큼(기록 학습이 아직 도움 안 됨)")
    if vc.get("auc"):
        s += f" · AUC {vc['auc']:.2f}(0.5=동전)"
    return s


def factor_item(c, ctx, side, b):
    key, dp, x, w = c
    info = FACTOR_INFO[key]
    return {"dp": dp, "name": info["name"], "now": describe(key, x, ctx, side), "why": info["why"],
            "refs": ", ".join(SHORT_REF.get(r, r) for r in info["refs"][:2]), "tag": learned_tag(key, b).strip(" ()")}


def build_view(res, other, cur, sim, notes, health, cfg, size, ev_min, sid, mk, blocks, tier=None):
    """한 방향(롱 또는 숏)의 판단 설명을 구조화된 dict로. 메일과 웹 페이지가 같이 씀."""
    side = res["side"]
    kr = "롱" if side == "long" else "숏"
    pl, ctx, b = res["plan"], res["ctx"], (cur.get("weights") or M.prior_vec()[0])
    T = kst(mk.close_ts[-1])
    tier = tier or ("full" if not blocks else "wait")
    alert = tier == "full"
    v = {"side": side, "kr": kr, "alert": alert, "tier": tier, "blocks": list(blocks), "p": res["p"], "ev": res["ev"],
         "p_rw": res["p_rw"], "p_struct": res["p_struct"], "ev_min": ev_min, "sid": sid,
         "entry": pl["entry"], "sl": pl["sl"], "tp1": pl["tp1"], "tp2": pl["tp2"],
         "rr1": pl["rr1"], "rr2": pl["rr2"], "stop_pct": pl["stop_pct"],
         "time": f"{T:%m/%d %H:%M}"}
    v["head"] = {"full": f"{kr} 고려", "lite": f"{kr} 가볍게 (크기 절반)"}.get(tier, f"관망 · {kr}") + \
        f" · 익절확률 {res['p']*100:.0f}% · 기대값 {res['ev']:+.2f}R"
    v["plan"] = [f"진입: {pl['entry']:,.1f} 부근 (확률·기대값은 이 가격 진입 기준이에요)",
                 f"손절: {pl['sl']:,.1f} ({pl['stop_pct']:.2f}%, {pl['sl_why']})",
                 f"익절1: {pl['tp1']:,.1f} ({pl['rr1']:.1f}R, {pl['tp1_why']}) → 절반 정리 후 손절을 본전으로",
                 f"익절2: {pl['tp2']:,.1f} ({pl['rr2']:.1f}R, {pl['tp2_why']})"]
    if size:
        v["size"] = [f"레버리지 {size['lev']}배(격리) · 증거금 자본의 {size['margin_pct']:.1f}% · 포지션 자본의 {size['notional_pct']:.0f}%",
                     f"손절 시 손실 자본의 {size['risk_pct']:.2f}% (상한 {cfg['risk_pct']}%, 1/4 켈리 {max(0, size['kelly_pct'])*cfg['kelly_frac']:.2f}%"
                     + (", 심리 점검으로 절반" if size["mult"] < 1 else "") + ")",
                     f"청산까지 거리 약 {size['liq_dist_pct']:.1f}% (손절의 {size['liq_dist_pct']/pl['stop_pct']:.1f}배)"]
        if size["capped"]:
            v["size"].append("증거금 상한에 걸려 포지션을 줄였어요.")
    else:
        v["size"] = ["켈리 기준으로 걸 만한 우위가 없어 권장 크기가 없어요 (들어가지 않는 쪽을 권해요)."]
    alts = res.get("alts") or []
    v["alts"] = [f"손절 {a['plan']['stop_pct']:.2f}%({a['plan']['sl_why'].split(',')[0]}) · 익절1 {a['plan']['rr1']:.1f}R → "
                 f"확률 {a['p']*100:.0f}%, 기대값 {a['ev']:+.2f}R" for a in alts[:3]]
    v["why"] = [f"아무 정보 없는 동전 던지기라면 이 손익비({pl['rr1']:.1f}R)에서 익절1이 먼저 닿을 확률은 {res['p_rw']*100:.0f}%예요.",
                f"가격 구조만 반영하면 {res['p_struct']*100:.0f}%, 아래 근거를 모두 반영하면 {res['p']*100:.0f}%로 봐요.",
                f"수수료·슬리피지(왕복 {cfg['fee_slip_pct']:.2f}%)까지 빼면 1번 걸 때 기대값은 {res['ev']:+.2f}R이에요"
                f" (알림 기준 {ev_min:.2f}R, 가볍게 {cfg.get('ev_min_lite', 0):.2f}R)."]
    if alts:
        v["why"].append(f"손절 폭·익절 목표를 달리한 계획 {len(alts) + 1}개 중 기대값이 가장 높은 것을 골랐어요"
                        f" (손절 {pl['stop_pct']:.2f}% = 변동성의 {pl['risk'] / pl['atr']:.1f}배).")
    if tier == "lite":
        v["why"].append("기대값이 알림 기준에는 못 미쳐 권장 크기를 절반으로 줄였어요.")
    v["pro"] = [factor_item(c, ctx, side, b) for c in res["contrib"] if c[1] > 0.001][:5]
    v["con"] = [factor_item(c, ctx, side, b) for c in res["contrib"] if c[1] < -0.001][:5]
    v["sim"] = None
    if sim:
        v["sim"] = (f"요인 구성이 가장 비슷했던 {sim['n']}번({kst(sim['first']):%Y-%m}~{kst(sim['last']):%Y-%m})에서"
                    f" 익절1이 먼저 닿은 건 {sim['wins']}번({sim['win_rate']*100:.0f}%)이었고, 평균 결과는 {sim['avg_r']:+.2f}R이었어요"
                    f" (동전 던지기 기대 {sim['base']*100:.0f}%).")
    v["kill"] = [f"15분봉이 손절가({pl['sl']:,.0f}) 너머에서 마감하면 즉시 폐기",
                 f"{cfg['horizon_bars']//4}시간 안에 익절1에 못 가면 정리 고려 (모델은 그 시간 안의 결과로 학습해요)",
                 "30분 안에 이 가격 근처에서 못 들어가면 폐기 (자리가 달라져요)"]
    v["notes"] = list(notes or [])
    v["other"] = None
    if other:
        okr = "롱" if other["side"] == "long" else "숏"
        v["other"] = f"반대 방향({okr})은 익절확률 {other['p']*100:.0f}%, 기대값 {other['ev']:+.2f}R로 봐요."
    ctxl = []
    for k, lab in (("funding", "펀딩"), ("oi_chg_1h", "OI 1h"), ("ls_ratio", "롱숏비"),
                   ("taker_buy", "시장가 매수"), ("fear_greed", "공포탐욕"), ("dxy_chg", "달러"),
                   ("nasdaq_chg", "나스닥"), ("us10y_bp", "10년물")):
        x = ctx.get(k)
        if x is None:
            continue
        if k == "funding":
            ctxl.append(f"{lab} {x:+.4f}%")
        elif k == "taker_buy":
            ctxl.append(f"{lab} {x*100:.0f}%")
        elif k == "us10y_bp":
            ctxl.append(f"{lab} {x:+.1f}bp")
        elif k == "ls_ratio":
            ctxl.append(f"{lab} {x:.2f}")
        elif k == "fear_greed":
            ctxl.append(f"{lab} {x:.0f}")
        else:
            ctxl.append(f"{lab} {x:+.2f}%")
    v["context"] = " · ".join(ctxl) or "(파생·거시 데이터 없음)"
    v["events"] = [f"{kst(t):%m/%d %H:%M} {ttl}" for t, ttl in mk.events if t >= mk.close_ts[-1]][:4]
    ns = ctx.get("news")
    v["headlines"] = []
    if ns and ns.get("top"):
        for h in ns["top"][:4]:
            tag = ("충격" if h["shock"] else "") + (f" 논조{h['tone']:+g}" if h["tone"] else "")
            v["headlines"].append({"src": h["src"], "title": h["title"], "tag": tag.strip()})
    v["health"] = (", ".join(f"{k}({x})" for k, x in health.items()) + " → 이 요인들은 0(중립)으로 두고 판단했어요."
                   if health else None)
    v["model"] = model_line(cur)
    return v


def view_text(v):
    """구조화된 판단 -> 메일 본문"""
    L = ["[BTC 판단] " + v["head"], f"기준: 15분봉 {v['time']} 마감 · 현재가 {v['entry']:,.1f}", ""]
    if v["blocks"]:
        L += ["지금은 알림 기준을 넘지 않아요: " + "; ".join(v["blocks"]), ""]
    L += ["■ 계획"] + v["plan"] + v["size"]
    L += ["", "■ 왜 이 확률인가"] + v["why"] + [""]
    fl = lambda f: f" {f['dp']*100:+.1f}%p  {f['name']} — {f['now']}. {f['why']}" + (  # noqa
        f" [{f['refs']}]" if f["refs"] else "") + (f" ({f['tag']})" if f["tag"] else "")
    L += ["■ 근거 (확률을 올린 것)"] + ([fl(f) for f in v["pro"]] or [" (뚜렷한 근거 없음)"])
    L += ["", "■ 반대 근거 (확률을 내린 것)"] + ([fl(f) for f in v["con"]] or [" (뚜렷한 반대 근거 없음)"])
    if v.get("alts"):
        L += ["", "■ 다른 손절 폭으로 세운 계획"] + ["- " + a for a in v["alts"]]
    if v["sim"]:
        L += ["", "■ 비슷했던 과거 상황", v["sim"]]
    L += ["", "■ 이 판단을 버릴 조건"] + ["- " + k for k in v["kill"]]
    if v["notes"]:
        L += ["", "■ 심리 점검"] + ["- " + n for n in v["notes"]]
    if v["other"]:
        L += ["", "■ " + v["other"]]
    L += ["", "■ 시장 맥락", v["context"]]
    if v["events"]:
        L.append("다가오는 미국 주요 일정: " + ", ".join(v["events"]))
    if v["headlines"]:
        L.append("최근 3시간 눈에 띈 헤드라인:")
        L += [f"- [{h['src']}] {h['title']} ({h['tag']})" for h in v["headlines"]]
    if v["health"]:
        L += ["", "못 본 데이터: " + v["health"]]
    L += ["", v["model"]]
    if v["sid"]:
        L += [f"기록 번호 {v['sid']}. 판단 페이지에서 '들어감/안 들어감/결과'를 남기거나 "
              f"python3 judge.py mark {v['sid']} took 처럼 남기면 심리 점검에 쓰여요."]
    return "[BTC 판단] " + v["head"], "\n".join(L)


def render(best, other, cur, sim, notes, health, cfg, size, ev_min, sid, mk, blocks):
    return view_text(build_view(best, other, cur, sim, notes, health, cfg, size, ev_min, sid, mk, blocks))


def retrain_mail(r, store):
    m = r["metrics"]
    vc, vi, vp = m["val_cand"], m["val_inc"], m["val_prior"]
    head = f"[BTC 판단] 모델 v{r['ver']} " + ("업데이트" if r["accept"] else "점검: 기존 유지")
    L = [head, "",
         f"기록 {m['n']:,}건(실시간 {m['n_live']:,}) 중 최근 25%를 학습에서 빼고 시험했어요.",
         f"오차(로그손실, 낮을수록 좋음): 새 후보 {vc['logloss']:.4f} · 기존 {vi['logloss']:.4f} · 연구근거만 {vp['logloss']:.4f}",
         "→ " + ("새 후보가 더 정확해서 바꿨어요. 하루에 바뀌는 폭은 제한해요." if r["accept"]
                 else "새 후보가 낫지 않아서 그대로 뒀어요. (우연히 맞춘 패턴을 따라가지 않으려는 장치예요)"),
         f"알림 기준 기대값: {r['ev_min']:.2f}R"]
    va = m["val_alerts"]
    if va["n"]:
        L.append(f"시험 구간에서 이 기준이면 {va['n']}번 알림, 평균 {va['avg_r']:+.3f}R (아무 때나 진입 {va['all_avg_r']:+.3f}R)")
    old, new = r["old"], r["new"]
    ch = sorted(range(1, len(new)), key=lambda k: -abs(new[k] - old[k]))[:5]
    ch = [k for k in ch if abs(new[k] - old[k]) > 0.002]
    if ch:
        L += ["", "많이 바뀐 요인:"]
        for k in ch:
            key = M.KEYS[k]
            L.append(f"- {FACTOR_INFO[key]['name']}: {old[k]:+.3f} → {new[k]:+.3f} (연구 출발점 {FACTOR_INFO[key]['prior']:+.3f})")
    return head, "\n".join(L)


def report_data(store, cfg):
    from .engine import model_weights
    import time
    b, cur = model_weights(store)
    now = int(time.time() * 1000)
    tot, lab = store.count()
    m = cur.get("metrics") or {}
    d = {"total": tot or 0, "labeled": lab or 0, "model": model_line(cur),
         "calib": m.get("calib") or [], "alerts": [], "mine": None, "weights": [], "history": [],
         "val_alerts": m.get("val_alerts"), "ev_min": cur.get("ev_min")}
    for days in (7, 30, 90):
        al = [a for a in store.alerts(since=now - days * 86400000) if a["label"] in (0, 1)]
        if al:
            d["alerts"].append({"days": days, "n": len(al),
                                "win": sum(a["label"] for a in al) / len(al),
                                "pexp": sum(a["p"] for a in al) / len(al),
                                "avg": sum(a["r_net"] for a in al) / len(al)})
    mine = [a for a in store.alerts() if a["my_r"] is not None]
    if mine:
        d["mine"] = {"n": len(mine), "avg": sum(a["my_r"] for a in mine) / len(mine)}
    for k, key in enumerate(M.KEYS[1:], start=1):
        info = FACTOR_INFO[key]
        d["weights"].append({"name": info["name"], "prior": info["prior"], "now": b[k],
                             "tag": learned_tag(key, b).strip(" ()")})
    for h in store.model_history(8):
        d["history"].append({"ver": h["ver"], "when": f"{kst(h['created']):%Y-%m-%d %H:%M}",
                             "note": h["note"], "ev_min": h["ev_min"]})
    return d


def report_text(store, cfg):
    d = report_data(store, cfg)
    L = ["[BTC 판단] 성적표", "", f"기록: 전체 {d['total']:,}건, 채점 끝난 것 {d['labeled']:,}건", d["model"]]
    if d["calib"]:
        L += ["", "확률이 믿을 만한가 (검증 구간, 예측 확률 → 실제 적중률):"]
        L += [f"- 예측 {p*100:4.0f}% → 실제 {a*100:4.0f}% ({n}건)" for p, a, n in d["calib"]]
    for a in d["alerts"]:
        L.append(f"최근 {a['days']}일 알림 {a['n']}번: 익절1 적중 {a['win']*100:.0f}% (예측 평균 {a['pexp']*100:.0f}%),"
                 f" 평균 {a['avg']:+.2f}R")
    if d["mine"]:
        L.append(f"직접 남긴 실제 결과 {d['mine']['n']}건: 평균 {d['mine']['avg']:+.2f}R")
    L += ["", "요인별 현재 가중치 (연구 출발점 → 지금):"]
    L += [f"- {w['name']}: {w['prior']:+.3f} → {w['now']:+.3f}" + (f" ({w['tag']})" if w["tag"] else "")
          for w in d["weights"]]
    L += ["", "모델 이력:"] + [f"- v{h['ver']} {h['when']} {h['note']} (기준 {h['ev_min']:.2f}R)" for h in d["history"]]
    L += ["", "참고 문헌:"] + [f"- {v}" for k, v in REFS.items()]
    return "\n".join(L)
