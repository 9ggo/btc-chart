# -*- coding: utf-8 -*-
"""인터넷 없이 가짜 시장 데이터로 전체 흐름을 점검하는 테스트.

  python3 tests/synth_test.py [days]

가짜 데이터에는 '추세가 이어지는 성질'과 '펀딩비가 쏠리면 반대로 가는 성질'을 일부러 넣었어요.
모델이 이걸 기록에서 찾아내는지(가중치가 그쪽으로 움직이는지), 모든 명령이 오류 없이 도는지 봅니다.
실제 시장 성능을 뜻하지 않아요.
"""
import math
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from btcjudge import engine as E               # noqa: E402
from btcjudge import model as M                # noqa: E402
from btcjudge.features import Market, M15, H1, H24   # noqa: E402
from btcjudge.store import Store               # noqa: E402
from btcjudge.explain import report_text       # noqa: E402

random.seed(7)


def make_world(days, end_ms):
    n = int(days * 96) + 500
    t0 = (end_ms // M15) * M15 - n * M15
    price, drift, crowd = 60000.0, 0.0, 0.0
    vol_reg = 0.0018
    m15, funding, oi, taker, ls = [], [], [], [], []
    oi_v = 5e9
    fr_acc = []
    for k in range(n):
        ts = t0 + k * M15
        if k % 96 == 0:
            vol_reg = max(0.0008, min(0.004, vol_reg * math.exp(random.gauss(0, 0.25))))
        drift = 0.995 * drift + random.gauss(0, vol_reg * 0.012)     # 천천히 움직이는 추세(모멘텀)
        crowd = 0.98 * crowd + 0.02 * (drift / vol_reg) * 20 + random.gauss(0, 0.05)
        rev = -0.00008 * crowd                                       # 쏠림의 반대 방향 압력
        r = drift + rev + random.gauss(0, vol_reg)
        o = price
        c = price * math.exp(r)
        hi = max(o, c) * (1 + abs(random.gauss(0, vol_reg * 0.5)))
        lo = min(o, c) * (1 - abs(random.gauss(0, vol_reg * 0.5)))
        v = 1000 * (1 + abs(r) / vol_reg) * math.exp(random.gauss(0, 0.3))
        m15.append({"ts": ts, "o": o, "h": hi, "l": lo, "c": c, "v": v})
        price = c
        fr_acc.append(0.01 + 0.01 * crowd + random.gauss(0, 0.003))
        close = ts + M15
        if close % (8 * H1) == 0:
            funding.append((close, sum(fr_acc) / len(fr_acc)))
            fr_acc = []
        if close % H1 == 0:
            oi_v *= math.exp(0.3 * crowd * 0.01 + random.gauss(0, 0.004))
            oi.append((close, oi_v))
            buy = 0.5 + 0.03 * math.tanh(drift / vol_reg * 5) + random.gauss(0, 0.02)
            taker.append((close, 1 - buy, buy))
            ls.append((close, math.exp(0.15 * crowd + random.gauss(0, 0.05))))
    series = {"funding": funding, "oi": oi, "taker": taker, "ls": ls}
    fg, dxy, ndq, tnx = [], [], [], []
    d, q, y = 100.0, 15000.0, 4.2
    for t in range(t0 - t0 % H1, end_ms + H1, H1):
        d *= math.exp(random.gauss(0, 0.0007))
        q *= math.exp(random.gauss(0, 0.002))
        y += random.gauss(0, 0.004)
        dxy.append((t, d))
        ndq.append((t, q))
        tnx.append((t, y))
        if t % H24 == 0:
            fg.append((t + H1, max(5, min(95, 50 + 30 * math.tanh(crowd / 3) + random.gauss(0, 5)))))
    series.update(fg=fg, dxy=dxy, nasdaq=ndq, us10y=tnx)
    return m15, series


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    now = int(time.time() * 1000)
    m15, series = make_world(days + 10, now)
    tmp = os.environ.get("SYNTH_DIR") or tempfile.mkdtemp()
    cfg = dict(E.DEFAULT_CFG)
    st = Store(os.path.join(tmp, "judge.db"))

    # 1) bootstrap: 마지막 10일은 '실시간'으로 남겨 둠
    cut = len(m15) - 10 * 96
    hist = Market(m15[:cut], series)
    t = time.time()
    rows = E.build_samples(hist, cfg, src="boot")
    print(f"[bootstrap] 표본 {len(rows):,}건, {time.time()-t:.1f}초, 익절1 비율 "
          f"{sum(r['label'] for r in rows)/len(rows)*100:.1f}%")
    st.add_samples(rows)
    t = time.time()
    r = E.retrain(st, cfg, first=True)
    print(f"[retrain] {time.time()-t:.1f}초")
    b = r["new"]
    for key in ("tsmom", "trend1h", "funding", "ls_crowd", "move1h"):
        k = M.KEYS.index(key)
        print(f"   {key:10s} 연구출발 {M.prior_vec()[0][k]:+.3f} → 학습 {b[k]:+.3f}")

    # 2) 실시간 흉내: 15분씩 앞으로 가며 cycle
    events = [(now + 50 * 60000, "CPI m/m"), (now + 26 * H1, "FOMC Statement")]
    news = [{"ts": now - k * 20 * 60000, "title": tt, "src": "TestWire"} for k, tt in enumerate(
        ["Bitcoin ETF sees record inflows", "SEC delays decision", "Exchange hacked, funds stolen",
         "Fed signals rate cut", "Crypto market steady", "Bitcoin rallies past resistance",
         "Regulators warn on leverage", "War fears weigh on stocks", "Analysts bullish on BTC"] * 3)]
    sent = []

    def notify(s, body):
        sent.append((s, body))

    calls = {"k": cut}

    def fake_live():
        k = calls["k"]
        mk = Market(m15[max(0, k - 600):k], series,
                    events=[(m15[k - 1]["ts"] + M15 + 50 * 60000, "CPI m/m")] if k % 7 == 0 else [],
                    news=[dict(x, ts=x["ts"] - now + m15[k - 1]["ts"]) for x in news])
        return mk, {"뉴스": "테스트"} if k % 5 == 0 else {}

    E.fetch_live = fake_live
    real_time = time.time
    alerts = 0
    tiers = {}
    N_LIVE = int(os.environ.get('SYNTH_LIVE', 300))
    # 알림 경로까지 점검하려고 기준을 일부러 낮춤 (실제 설정 아님)
    cfg_live = dict(cfg, ev_min_fixed=-0.6, p_min=0.0, fee_slip_pct=0.0)
    t = real_time()
    for step in range(N_LIVE):
        calls["k"] = cut + step + 1
        cur_close = m15[calls["k"] - 1]["ts"] + M15
        time.time = lambda c=cur_close: c / 1000 + 30
        out = E.cycle(st, cfg_live if step < N_LIVE // 2 else cfg, notify, verbose=False)
        alerts += out["alert"]
        lv = st.get("latest_view")
        if lv and lv.get("views") and step >= N_LIVE // 2:
            tiers[lv["views"][0]["tier"]] = tiers.get(lv["views"][0]["tier"], 0) + 1
    time.time = real_time
    print(f"[live] {N_LIVE}번 판단, 알림 {alerts}번, {real_time()-t:.1f}초 (1회 평균 {(real_time()-t)/N_LIVE*1000:.0f}ms)")
    tot, lab = st.count()
    print(f"[tier] 기본 설정으로 본 마지막 {sum(tiers.values())}번: {tiers}")
    print(f"[store] 전체 {tot:,}, 채점 {lab:,}, 실시간 채점 {st.count('live')[1]}")
    if sent:
        print("\n----- 알림 메일 예시 -----")
        print(sent[0][1])
    # 3) now (강제 설명)
    out = E.cycle(st, cfg, None, dry=True, force_explain=True, verbose=False)
    print("\n----- now 예시 (앞부분) -----")
    print("\n".join(out["body"].splitlines()[:14]))
    # 3-1) 봉 중간 현재가 갱신 (1분마다)
    from btcjudge import data as D
    from btcjudge.engine import _LAST
    last = _LAST["mk"]
    for bump in (1.004, 0.996, 1.012):
        D.okx_forming = lambda b="15m", c=last.c[-1] * bump: {"ts": last.close_ts[-1], "o": last.c[-1], "h": max(c, last.c[-1]),
                                                              "l": min(c, last.c[-1]), "c": c, "v": 1.0}
        E.cycle(st, cfg, None, live=True, verbose=False)
        lv = st.get("latest_view")
        vs = lv["views"]
        assert lv["live"] and abs(lv["price"] - last.c[-1] * bump) < 1e-6
        for v in vs:
            assert (v["sl"] < v["entry"] < v["tp1"]) if v["side"] == "long" else (v["tp1"] < v["entry"] < v["sl"]), v["plan"]
        print(f"[live+{(bump-1)*100:+.1f}%] 현재가 {lv['price']:,.1f} → " + " / ".join(
            f"{v['kr']} 진입 {v['entry']:,.0f} 손절 {v['sl']:,.0f} {v['p']*100:.0f}% {v['ev']:+.2f}R" for v in vs)
            + f" · 차트 봉 {len(lv['candles'])}")
    # 4) mark, retrain again, report
    al = st.alerts()
    if al:
        st.mark(al[0]["id"], took="took", my_r=-1.0)
        if len(al) > 1:
            st.mark(al[1]["id"], took="took", my_r=-1.1)
    r2 = E.retrain(st, cfg, verbose=False)
    from btcjudge.explain import retrain_mail
    print("\n----- 재학습 메일 -----")
    print(retrain_mail(r2, st)[1])
    print("\n----- 성적표 (앞부분) -----")
    print("\n".join(report_text(st, cfg).splitlines()[:25]))
    # 5) 판단 페이지
    import urllib.request
    import urllib.parse
    from btcjudge import web
    cfg_web = dict(cfg, web_port=18765)
    web.start(os.path.join(tmp, "judge.db"), cfg_web)
    html_ = urllib.request.urlopen("http://127.0.0.1:18765/").read().decode("utf-8")
    api = urllib.request.urlopen("http://127.0.0.1:18765/api/state").read()
    sid = st.recent(1)[0]["id"]
    data = urllib.parse.urlencode({"id": sid, "act": "r", "r": "1.5", "token": web.TOKEN}).encode()
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18765/mark", data=data))
    bad = urllib.parse.urlencode({"id": sid, "act": "skip", "token": "x"}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18765/mark", data=bad))
        print("!! 토큰 없는 표시가 통과됨")
    except Exception:
        pass
    st2 = Store(os.path.join(tmp, "judge.db"))
    r = [x for x in st2.recent(5) if x["id"] == sid][0]
    out_html = os.path.join(os.environ.get("SYNTH_OUT", tmp), "page_preview.html")
    open(out_html, "w", encoding="utf-8").write(html_)
    print(f"\n[web] 페이지 {len(html_):,}자, API {len(api):,}바이트, 표시 저장 확인: {r['took']} {r['my_r']}, 미리보기 {out_html}")
    print("\nOK")


if __name__ == "__main__":
    main()
