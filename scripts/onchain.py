# 비트코인 거래소 보유량(Coin Metrics 무료 API, SplyExNtv)을 받아 onchain.json으로 저장.
# 단타 판단 화면(volspike.html)의 '거래소 보유량 필터'용.
#  - chg30 = 30일 변화율, pct = 그 값이 과거 365일 안에서 몇 번째인지(0~1, pandas rank(pct=True)와 같은 방식)
#  - 백테스트와 같게 D일 값은 D+2일 00:00 UTC부터 사용(usable_from)
#  - pct <= 0.5: 롱만 허용(코인이 덜 들어오거나 빠지는 중), pct >= 0.5: 숏만 허용
import json, sys, datetime, urllib.request, urllib.parse

BASE = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"

def fetch():
    q = {"assets": "btc", "metrics": "SplyExNtv", "frequency": "1d", "page_size": "10000",
         "start_time": (datetime.date.today() - datetime.timedelta(days=800)).isoformat()}
    url = BASE + "?" + urllib.parse.urlencode(q)
    rows = []
    while url:
        req = urllib.request.Request(url, headers={"User-Agent": "btc-chart-onchain"})
        d = json.load(urllib.request.urlopen(req, timeout=60))
        rows += d.get("data", [])
        url = d.get("next_page_url")
    out = []
    for r in rows:
        v = r.get("SplyExNtv")
        if v in (None, ""): continue
        out.append((r["time"][:10], float(v)))
    out.sort()
    return out

def pct_rank(window, x):
    # pandas rank(pct=True, method='average') 의 마지막 값
    less = sum(1 for w in window if w < x)
    eq = sum(1 for w in window if w == x)
    return (less + (eq + 1) / 2) / len(window)

rows = fetch()
if len(rows) < 400:
    sys.exit(f"not enough rows: {len(rows)}")
dates = [r[0] for r in rows]
sply = [r[1] for r in rows]
chg = [None] * len(rows)
for i in range(30, len(rows)):
    chg[i] = sply[i] / sply[i - 30] - 1
res = []
for i in range(len(rows)):
    if chg[i] is None: continue
    win = [c for c in chg[max(0, i - 364):i + 1] if c is not None]
    if len(win) < 200: continue
    d = datetime.date.fromisoformat(dates[i])
    res.append({"date": dates[i], "sply": round(sply[i], 1), "chg30": round(chg[i], 6),
                "pct": round(pct_rank(win, chg[i]), 4),
                "usable_from": (d + datetime.timedelta(days=2)).isoformat() + "T00:00Z"})
last = res[-1]
out = {"source": "Coin Metrics Community API (SplyExNtv)", "metric": "BTC exchange supply, 30d change percentile (365d)",
       "updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
       "rule": "pct<=0.5 long only, pct>=0.5 short only; day D usable from D+2 00:00 UTC",
       "latest": last, "rows": res[-120:]}
json.dump(out, open("onchain.json", "w"), ensure_ascii=False, indent=1)
print("last", last, "rows", len(rows))
