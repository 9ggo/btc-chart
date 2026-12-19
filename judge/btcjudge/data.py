# -*- coding: utf-8 -*-
"""외부 데이터 수집. 표준 라이브러리만 사용.

모든 시계열은 [(ts_ms, value...)] 형태, ts는 '그 값이 확정된 시각'(봉이면 마감 시각)으로
맞춥니다. 그래야 과거 재현(백테스트)에서 미래 정보를 쓰지 않아요.
실패한 소스는 빈 리스트/None을 돌려주고, 판단 메일에 '못 본 데이터'로 표시됩니다.
"""
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

UA = {"User-Agent": "Mozilla/5.0 (btc-judge; personal research tool)"}
OKX = "https://www.okx.com"
INST = "BTC-USDT-SWAP"
M15 = 15 * 60 * 1000
H1 = 60 * 60 * 1000


def http(url, params=None, timeout=15, retries=3, raw=False):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            return b if raw else json.loads(b.decode("utf-8"))
        except Exception as e:  # noqa
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"요청 실패 {url[:80]}: {last}")


def okx(path, params=None):
    js = http(OKX + path, params)
    if str(js.get("code")) != "0":
        raise RuntimeError(f"OKX {js.get('code')}: {js.get('msg')}")
    return js["data"]


# ---------------------------------------------------------------- 캔들
def okx_forming(bar="15m"):
    """지금 만들어지는 봉 하나(확정 전). dict(ts, o, h, l, c, v)"""
    rows = okx("/api/v5/market/candles", {"instId": INST, "bar": bar, "limit": 2})
    r = max(rows, key=lambda x: int(x[0]))
    return {"ts": int(r[0]), "o": float(r[1]), "h": float(r[2]), "l": float(r[3]), "c": float(r[4]),
            "v": float(r[5]), "confirm": r[8] if len(r) > 8 else "0"}


def okx_candles(bar="15m", n=600, end_ms=None, sleep=0.11, progress=False):
    """확정 봉만. 오래된 것 -> 최신. dict(ts=시작ms, o,h,l,c,v). n개까지 과거로 페이지."""
    out = {}
    after = str(end_ms) if end_ms else None
    first = True
    while len(out) < n:
        p = {"instId": INST, "bar": bar, "limit": 100}
        if after:
            p["after"] = after
        path = "/api/v5/market/candles" if (first and not end_ms) else "/api/v5/market/history-candles"
        rows = okx(path, p)
        first = False
        if not rows:
            break
        for r in rows:
            if r[8] != "1":
                continue
            ts = int(r[0])
            out[ts] = {"ts": ts, "o": float(r[1]), "h": float(r[2]), "l": float(r[3]),
                       "c": float(r[4]), "v": float(r[6])}
        after = rows[-1][0]
        if progress and len(out) % 2000 < 100:
            d = datetime.fromtimestamp(int(after) / 1000, timezone.utc).strftime("%Y-%m-%d")
            print(f"  캔들 {len(out):,}개 ({d}까지)", flush=True)
        time.sleep(sleep)
    return [out[k] for k in sorted(out)][-n:]


# ---------------------------------------------------------------- 파생상품
def okx_funding_history(max_pages=60):
    """정산된 펀딩비. 실시간·과거 모두 같은 정의(마지막 정산값)를 써서 학습과 실전을 맞춤."""
    out = {}
    after = None
    for _ in range(max_pages):
        p = {"instId": INST, "limit": 100}
        if after:
            p["after"] = after
        try:
            rows = okx("/api/v5/public/funding-rate-history", p)
        except Exception:
            break
        if not rows:
            break
        for r in rows:
            out[int(r["fundingTime"])] = float(r["realizedRate"] or r["fundingRate"]) * 100
        after = rows[-1]["fundingTime"]
        time.sleep(0.15)
    return sorted(out.items())


def okx_funding_now():
    try:
        f = okx("/api/v5/public/funding-rate", {"instId": INST})[0]
        return float(f["fundingRate"]) * 100
    except Exception:
        return None


def _rubik(path, period, extra=None):
    p = {"ccy": "BTC", "period": period}
    if extra:
        p.update(extra)
    try:
        return okx(path, p)
    except Exception:
        return []


def _rubik_hist(path, period, cols, max_pages=40):
    """instId 기반 과거 페이지 조회 (지원 안 되면 빈 리스트)"""
    step = {"5m": 300000, "15m": M15, "1H": H1}[period]
    out = {}
    end = None
    for _ in range(max_pages):
        p = {"instId": INST, "period": period, "limit": 100}
        if end:
            p["end"] = end
        try:
            rows = okx(path, p)
        except Exception:
            break
        if not rows:
            break
        for r in rows:
            out[int(r[0]) + step] = tuple(float(r[c]) for c in cols)
        oldest = min(int(r[0]) for r in rows)
        if end and oldest >= int(end):
            break
        end = str(oldest - 1)
        time.sleep(0.15)
    return sorted((k,) + v for k, v in out.items())


def okx_oi_hist(period="1H", max_pages=40):
    """[(확정ts, oi_usd)]"""
    return _rubik_hist("/api/v5/rubik/stat/contracts/open-interest-history", period, [3], max_pages)


def okx_taker_hist(period="1H", max_pages=40):
    """[(확정ts, sell, buy)]"""
    return _rubik_hist("/api/v5/rubik/stat/taker-volume-contract", period, [1, 2], max_pages)


def okx_ls_hist(period="1H", max_pages=40):
    return _rubik_hist("/api/v5/rubik/stat/contracts/long-short-account-ratio-contract", period, [1], max_pages)


def okx_oi(period="5m"):
    """[(확정ts, oi_usd)] 오래된->최신"""
    step = {"5m": 300000, "1H": H1, "1D": 86400000}[period]
    rows = _rubik("/api/v5/rubik/stat/contracts/open-interest-volume", period)
    return sorted((int(r[0]) + step, float(r[1])) for r in rows)


def okx_taker(period="5m"):
    """[(확정ts, sell, buy)]"""
    step = {"5m": 300000, "1H": H1, "1D": 86400000}[period]
    rows = _rubik("/api/v5/rubik/stat/taker-volume", period, {"instType": "CONTRACTS"})
    return sorted((int(r[0]) + step, float(r[1]), float(r[2])) for r in rows)


def okx_ls(period="5m"):
    step = {"5m": 300000, "1H": H1, "1D": 86400000}[period]
    rows = _rubik("/api/v5/rubik/stat/contracts/long-short-account-ratio", period)
    return sorted((int(r[0]) + step, float(r[1])) for r in rows)


# ---------------------------------------------------------------- 심리 지수
def fear_greed(limit=2):
    """[(확정ts, value)] alternative.me 일간 지수 (0=극단적 공포, 100=극단적 탐욕)"""
    try:
        js = http("https://api.alternative.me/fng/", {"limit": limit, "format": "json"})
        # 그날 값은 UTC 0시 무렵 발표 -> 1시간 여유를 두고 확정으로 봄
        return sorted((int(d["timestamp"]) * 1000 + H1, float(d["value"])) for d in js["data"])
    except Exception:
        return []


# ---------------------------------------------------------------- 거시 (야후 파이낸스)
YAHOO = {"dxy": "DX-Y.NYB", "nasdaq": "NQ=F", "us10y": "^TNX"}


def yahoo_hourly(symbol, rng="5d"):
    """[(확정ts, close)]"""
    try:
        js = http(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}",
                  {"range": rng, "interval": "1h"})
        r = js["chart"]["result"][0]
        ts = r["timestamp"]
        cl = r["indicators"]["quote"][0]["close"]
        return [(int(t) * 1000 + H1, float(c)) for t, c in zip(ts, cl) if c is not None]
    except Exception:
        return []


# ---------------------------------------------------------------- 경제 일정
def econ_calendar():
    """이번 주 미국 고영향 일정 [(ts_ms, 제목)]. ForexFactory 공개 JSON."""
    out = []
    for url in ("https://nfs.faireconomy.media/ff_calendar_thisweek.json",
                "https://nfs.faireconomy.media/ff_calendar_nextweek.json"):
        try:
            rows = http(url, retries=2)
        except Exception:
            continue
        for e in rows:
            if e.get("country") != "USD" or e.get("impact") != "High":
                continue
            try:
                t = datetime.fromisoformat(e["date"]).timestamp() * 1000
            except Exception:
                continue
            out.append((int(t), e.get("title", "")))
    return sorted(set(out))


# ---------------------------------------------------------------- 뉴스 (RSS)
FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("Google 뉴스·비트코인", "https://news.google.com/rss/search?q=bitcoin+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google 뉴스·연준/거시", "https://news.google.com/rss/search?q=(Federal+Reserve+OR+CPI+OR+inflation+OR+Treasury+yields)+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Google 뉴스·지정학", "https://news.google.com/rss/search?q=(war+OR+missile+OR+sanctions+OR+tariff+OR+invasion)+when:1d&hl=en-US&gl=US&ceid=US:en"),
]


def _parse_date(s):
    from email.utils import parsedate_to_datetime
    try:
        return int(parsedate_to_datetime(s).timestamp() * 1000)
    except Exception:
        pass
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:
        return None


def news(max_per_feed=40):
    """[{ts, title, src}] 중복 제목 제거"""
    items, seen = [], set()
    for name, url in FEEDS:
        try:
            raw = http(url, raw=True, retries=2)
            root = ET.fromstring(raw)
        except Exception:
            continue
        n = 0
        for it in root.iter():
            tag = it.tag.split("}")[-1]
            if tag not in ("item", "entry"):
                continue
            title = date = None
            for ch in it:
                t = ch.tag.split("}")[-1]
                if t == "title":
                    title = (ch.text or "").strip()
                elif t in ("pubDate", "published", "updated") and not date:
                    date = (ch.text or "").strip()
            if not title:
                continue
            key = re.sub(r"\W+", " ", title.lower())[:80]
            if key in seen:
                continue
            seen.add(key)
            ts = _parse_date(date) if date else None
            if ts:
                items.append({"ts": ts, "title": title, "src": name})
            n += 1
            if n >= max_per_feed:
                break
    items.sort(key=lambda x: -x["ts"])
    return items
