# -*- coding: utf-8 -*-
"""판단 결과를 브라우저로 보는 작은 웹 페이지 (파이썬 표준 라이브러리만 사용)

  http://localhost:8765  (기본: 이 컴퓨터에서만 열림)
"""
import html
import json
import secrets
import threading
import time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .store import Store
from .explain import report_data

KST = timezone(timedelta(hours=9))
TOKEN = secrets.token_hex(8)


def e(x):
    return html.escape(str(x), quote=True)


def kst(ms):
    return datetime.fromtimestamp(ms / 1000, KST)


CSS = """
:root{--bg:#0f1115;--card:#171a21;--line:#2a2f3a;--tx:#e6e8ee;--mut:#9aa3b2;--up:#2fbf71;--dn:#ef5b5b;--acc:#f0b90b;--blue:#5b9cf0}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.55 -apple-system,"Segoe UI","Malgun Gothic",sans-serif}
a{color:var(--blue)}main{max-width:1180px;margin:0 auto;padding:14px}
header{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:baseline;margin-bottom:10px}
header h1{font-size:20px;margin:0}header .mut{color:var(--mut)}
nav{display:flex;gap:14px;margin:4px 0 14px}nav a{text-decoration:none}
.pill{padding:2px 10px;border-radius:99px;font-weight:600;font-size:13px}
.pill.go{background:var(--acc);color:#000}.pill.wait{background:var(--line);color:var(--tx)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:14px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}@media(max-width:860px){.grid{grid-template-columns:1fr}}
h2{font-size:17px;margin:0 0 8px}h3{font-size:14px;margin:14px 0 6px;color:var(--mut);font-weight:600}
ul{margin:0;padding-left:18px}li{margin:3px 0}.mut{color:var(--mut)}.small{font-size:13px}
.long h2{color:var(--up)}.short h2{color:var(--dn)}
.blocks{background:#20242d;border-radius:8px;padding:8px 10px;font-size:13px;color:var(--mut)}
.fac{display:grid;grid-template-columns:64px 1fr;gap:2px 10px;margin:6px 0}
.fac .dp{font-weight:700;text-align:right}.fac .pos{color:var(--up)}.fac .neg{color:var(--dn)}
.bar{height:6px;border-radius:3px;margin-top:3px}
.probs{display:flex;gap:10px;flex-wrap:wrap;margin:6px 0}
.probs div{flex:1;min-width:90px;background:#20242d;border-radius:8px;padding:6px 8px;text-align:center}
.probs b{display:block;font-size:20px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:5px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:600}td.num{text-align:right}
.win{color:var(--up)}.loss{color:var(--dn)}
form.mk{display:inline-flex;gap:4px;align-items:center}form.mk input[type=text]{width:52px;background:#0f1115;color:var(--tx);border:1px solid var(--line);border-radius:6px;padding:2px 4px}
button{background:#262b36;color:var(--tx);border:1px solid var(--line);border-radius:6px;padding:2px 8px;cursor:pointer;font-size:12px}
button:hover{border-color:var(--blue)}
.warn{background:#3a2a10;border:1px solid #6b4b12;color:#ffd48a;border-radius:10px;padding:10px 12px;margin-bottom:14px}
footer{color:var(--mut);font-size:12px;text-align:center;margin:20px 0}
"""

JS = """
let busy=false;document.addEventListener('focusin',()=>busy=true);document.addEventListener('focusout',()=>busy=false);
setInterval(()=>{if(!busy)location.reload()},60000);
"""


# ---------------------------------------------------------------- 조각
def chart_svg(candles, v):
    if not candles:
        return ""
    W, H, P = 1100, 260, 8
    lv = [x for x in (v.get("entry"), v.get("sl"), v.get("tp1"), v.get("tp2")) if x] if v else []
    hi = max([c[2] for c in candles] + lv)
    lo = min([c[3] for c in candles] + lv)
    span = (hi - lo) or 1
    y = lambda p: P + (hi - p) / span * (H - 2 * P)  # noqa
    n = len(candles)
    cw = (W - 120) / n
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="display:block">']
    for k, (t, o, h, l, c) in enumerate(candles):
        x = 4 + k * cw + cw / 2
        col = "#2fbf71" if c >= o else "#ef5b5b"
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{y(h):.1f}" y2="{y(l):.1f}" stroke="{col}" stroke-width="1"/>')
        top, bot = y(max(o, c)), y(min(o, c))
        out.append(f'<rect x="{x-cw*0.35:.1f}" y="{top:.1f}" width="{cw*0.7:.1f}" height="{max(1, bot-top):.1f}" fill="{col}"/>')
    if v:
        for key, lab, col in (("tp2", "익절2", "#2fbf71"), ("tp1", "익절1", "#2fbf71"),
                              ("entry", "진입", "#f0b90b"), ("sl", "손절", "#ef5b5b")):
            p = v.get(key)
            if not p:
                continue
            out.append(f'<line x1="0" x2="{W-116}" y1="{y(p):.1f}" y2="{y(p):.1f}" stroke="{col}" '
                       f'stroke-dasharray="5 4" stroke-width="1.2"/>')
            out.append(f'<text x="{W-112}" y="{y(p)+4:.1f}" fill="{col}" font-size="12">{lab} {p:,.0f}</text>')
    out.append("</svg>")
    t0, t1 = kst(candles[0][0]), kst(candles[-1][0])
    return ("".join(out) + f'<div class="mut small">최근 24시간 15분봉 ({t0:%m/%d %H:%M} ~ {t1:%m/%d %H:%M}) · '
            f'점선은 기대값이 높은 쪽({e(v["kr"]) if v else ""}) 계획</div>')


def fac_html(items, pos):
    if not items:
        return f'<div class="mut small">뚜렷한 {"근거" if pos else "반대 근거"} 없음</div>'
    mx = max(abs(f["dp"]) for f in items) or 1
    rows = []
    for f in items:
        w = abs(f["dp"]) / mx * 100
        rows.append(
            f'<div class="fac"><div class="dp {"pos" if pos else "neg"}">{f["dp"]*100:+.1f}%p</div>'
            f'<div><b>{e(f["name"])}</b> — {e(f["now"])}'
            f'<div class="bar" style="width:{w:.0f}%;background:{"var(--up)" if pos else "var(--dn)"}"></div>'
            f'<div class="mut small">{e(f["why"])}'
            + (f' [{e(f["refs"])}]' if f["refs"] else "") + (f' · <i>{e(f["tag"])}</i>' if f["tag"] else "")
            + '</div></div></div>')
    return "".join(rows)


def mark_form(sid, compact=False):
    if not sid:
        return ""
    return (f'<form class="mk" method="post" action="/mark">'
            f'<input type="hidden" name="id" value="{int(sid)}"><input type="hidden" name="token" value="{TOKEN}">'
            f'<button name="act" value="took">들어감</button><button name="act" value="skip">안 들어감</button>'
            f'<input type="text" name="r" placeholder="결과 R"><button name="act" value="r">결과 저장</button></form>'
            + ("" if compact else '<div class="mut small">실제로 들어갔는지, 결과가 몇 R이었는지 남기면 연속 손실·과잉매매 점검에 쓰여요.</div>'))


def side_card(v):
    cls = v["side"]
    parts = [f'<div class="card {cls}"><h2>{e(v["head"])}</h2>']
    tier = v.get("tier") or ("wait" if v["blocks"] else "full")
    if tier == "wait":
        parts.append('<div class="blocks">관망하는 이유: ' + e("; ".join(v["blocks"])) + "</div>")
    elif tier == "lite":
        parts.append('<div class="blocks" style="color:var(--acc)">가볍게 들어갈 만한 자리예요. 기대값이 알림 기준엔 못 미쳐 크기는 절반이에요.</div>')
    else:
        parts.append('<div class="blocks" style="color:var(--acc)">알림 기준을 모두 넘었어요.</div>')
    parts.append('<div class="probs">'
                 f'<div><span class="mut small">동전 던지기</span><b>{v["p_rw"]*100:.0f}%</b></div>'
                 f'<div><span class="mut small">가격 구조만</span><b>{v["p_struct"]*100:.0f}%</b></div>'
                 f'<div><span class="mut small">모든 근거</span><b>{v["p"]*100:.0f}%</b></div>'
                 f'<div><span class="mut small">기대값</span><b>{v["ev"]:+.2f}R</b></div></div>')
    parts.append("<h3>계획</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in v["plan"] + v["size"]) + "</ul>")
    parts.append("<h3>왜 이 확률인가</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in v["why"]) + "</ul>")
    parts.append("<h3>근거 (확률을 올린 것)</h3>" + fac_html(v["pro"], True))
    parts.append("<h3>반대 근거 (확률을 내린 것)</h3>" + fac_html(v["con"], False))
    if v.get("alts"):
        parts.append("<h3>다른 손절 폭으로 세운 계획</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in v["alts"]) + "</ul>")
    if v["sim"]:
        parts.append(f"<h3>비슷했던 과거 상황</h3><div>{e(v['sim'])}</div>")
    parts.append("<h3>이 판단을 버릴 조건</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in v["kill"]) + "</ul>")
    if v["notes"]:
        parts.append("<h3>심리 점검</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in v["notes"]) + "</ul>")
    if v["sid"]:
        parts.append(f'<h3>기록 {int(v["sid"])}번</h3>' + mark_form(v["sid"]))
    parts.append("</div>")
    return "".join(parts)


def now_section(st):
    view = st.get("latest_view")
    err = st.get("latest_error")
    out = []
    if err:
        out.append(f'<div class="warn">{e(err)}</div>')
    if not view:
        out.append('<div class="card">첫 판단을 준비하고 있어요. 1~2분 뒤 자동으로 새로고침돼요.'
                   '<div class="mut small">처음이라면 명령창에서 <code>judge.py bootstrap</code>을 한 번 돌려야 '
                   '과거 기록으로 보정된 판단이 나와요.</div></div>')
        return "".join(out), None
    age = (time.time() * 1000 - view["updated"]) / 60000
    if age > 35:
        out.append(f'<div class="warn">마지막 판단이 {age:.0f}분 전이에요. 프로그램이 멈췄거나 인터넷이 끊겼을 수 있어요.</div>')
    if view.get("note"):
        out.append(f'<div class="card">{e(view["note"])}</div>')
    vs = view.get("views") or []
    best = vs[0] if vs else None
    out.append('<div class="card">' + chart_svg(view.get("candles"), best) + "</div>")
    if vs:
        out.append('<div class="grid">' + "".join(side_card(v) for v in vs) + "</div>")
        b = best
        ctx = [f"<h3>시장 맥락</h3><div>{e(b['context'])}</div>"]
        if b["events"]:
            ctx.append("<h3>다가오는 미국 주요 일정</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in b["events"]) + "</ul>")
        if b["headlines"]:
            ctx.append("<h3>최근 3시간 눈에 띈 헤드라인</h3><ul>" + "".join(
                f"<li><span class='mut'>[{e(h['src'])}]</span> {e(h['title'])} <span class='mut small'>{e(h['tag'])}</span></li>"
                for h in b["headlines"]) + "</ul>")
        if b["health"]:
            ctx.append(f"<h3>못 본 데이터</h3><div class='mut'>{e(b['health'])}</div>")
        ctx.append(f"<h3>모델</h3><div class='mut'>{e(b['model'])}</div>")
        out.append('<div class="card">' + "".join(ctx) + "</div>")
    return "".join(out), view


def history_section(st):
    rows = st.recent(48)
    if not rows:
        return '<div class="card mut">아직 실시간 기록이 없어요.</div>'
    tr = []
    for r in rows:
        kr = "롱" if r["side"] == "long" else "숏"
        if r["label"] in (0, 1):
            res = f'<span class="{"win" if r["r_net"] and r["r_net"] > 0 else "loss"}">{r["r_net"]:+.2f}R</span>' + (
                " (익절1)" if r["label"] == 1 else "")
        elif r["label"] == -1:
            res = '<span class="mut">채점 불가</span>'
        else:
            res = '<span class="mut">진행 중</span>'
        mine = {"took": "들어감", "skip": "안 들어감"}.get(r["took"], "")
        if r["my_r"] is not None:
            mine += f" {r['my_r']:+.2f}R"
        tr.append(f"<tr><td>{kst(r['t']):%m/%d %H:%M}</td><td>{kr}</td><td class='num'>{r['p']*100:.0f}%</td>"
                  f"<td class='num'>{r['ev']:+.2f}R</td><td>{'알림' if r['alerted'] else ''}</td>"
                  f"<td>{res}</td><td>{e(mine)}</td><td>{mark_form(r['id'], True) if r['alerted'] or r['took'] else ''}</td></tr>")
    return ('<div class="card"><h2>최근 판단 기록</h2><div class="mut small">15분봉마다 기대값이 높은 쪽 한 줄. '
            '결과는 6시간 안에 익절1·손절·시간 초과 중 무엇이 먼저였는지로 채점해요(수수료 뺀 R).</div>'
            '<div style="overflow-x:auto"><table><tr><th>봉 마감</th><th>방향</th><th>익절확률</th><th>기대값</th>'
            '<th></th><th>결과</th><th>내 표시</th><th></th></tr>' + "".join(tr) + "</table></div></div>")


def report_section(st, cfg):
    d = report_data(st, cfg)
    out = ['<div class="card"><h2>성적표</h2>',
           f"<div>기록 {d['total']:,}건 · 채점 끝난 것 {d['labeled']:,}건</div><div class='mut'>{e(d['model'])}</div>"]
    if d["calib"]:
        out.append("<h3>확률이 믿을 만한가 (학습에 안 쓴 검증 구간)</h3><table><tr><th>예측 확률</th><th>실제 적중률</th><th>건수</th><th></th></tr>")
        for p, a, n in d["calib"]:
            out.append(f"<tr><td class='num'>{p*100:.0f}%</td><td class='num'>{a*100:.0f}%</td><td class='num'>{n}</td>"
                       f"<td><div class='bar' style='width:{p*100:.0f}%;background:var(--mut)'></div>"
                       f"<div class='bar' style='width:{a*100:.0f}%;background:var(--blue)'></div></td></tr>")
        out.append("</table><div class='mut small'>회색 = 예측, 파랑 = 실제. 두 막대가 비슷할수록 확률을 믿을 만해요.</div>")
    va = d.get("val_alerts")
    if va and va.get("n"):
        out.append(f"<h3>검증 구간에서 알림 기준({d['ev_min']:.2f}R)을 넘은 자리만 골랐다면</h3>"
                   f"<div>{va['n']}번, 평균 {va['avg_r']:+.3f}R (아무 때나 들어간 평균 {va['all_avg_r']:+.3f}R)</div>")
    if d["alerts"]:
        out.append("<h3>실제 알림 성적</h3><ul>" + "".join(
            f"<li>최근 {a['days']}일 {a['n']}번: 익절1 적중 {a['win']*100:.0f}% (예측 평균 {a['pexp']*100:.0f}%), 평균 {a['avg']:+.2f}R</li>"
            for a in d["alerts"]) + "</ul>")
    if d["mine"]:
        out.append(f"<div>직접 남긴 실제 결과 {d['mine']['n']}건: 평균 {d['mine']['avg']:+.2f}R</div>")
    out.append("<h3>요인별 가중치 (연구 출발점 → 지금)</h3><div style='overflow-x:auto'><table><tr><th>요인</th>"
               "<th class='num'>출발점</th><th class='num'>지금</th><th>기록이 말하는 것</th></tr>")
    for w in d["weights"]:
        out.append(f"<tr><td>{e(w['name'])}</td><td class='num'>{w['prior']:+.3f}</td><td class='num'>{w['now']:+.3f}</td>"
                   f"<td class='mut'>{e(w['tag'])}</td></tr>")
    out.append("</table></div>")
    if d["history"]:
        out.append("<h3>모델 이력</h3><ul>" + "".join(
            f"<li>v{h['ver']} {e(h['when'])} — {e(h['note'])} (알림 기준 {h['ev_min']:.2f}R)</li>" for h in d["history"])
            + "</ul>")
    out.append("</div>")
    return "".join(out)


def page(st, cfg):
    body_now, view = now_section(st)
    head = "BTC 판단"
    status = ""
    if view:
        vs = view.get("views") or []
        t0 = (vs[0].get("tier") or ("wait" if vs[0]["blocks"] else "full")) if vs else "wait"
        lab = {"full": vs[0]["kr"] + " 고려", "lite": vs[0]["kr"] + " 가볍게"}.get(t0, "관망") if vs else "관망"
        status = (f'<span class="pill {"go" if t0 != "wait" else "wait"}">{e(lab)}</span>'
                  f'<span>현재가 <b>{view["price"]:,.1f}</b></span>'
                  f'<span class="mut">기준 봉 {e(view["time"])} 마감 · {kst(view["updated"]):%H:%M:%S} 갱신</span>')
    return ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{head}</title><style>{CSS}</style></head><body><main>"
            f"<header><h1>{head}</h1>{status}</header>"
            "<nav><a href='#now'>지금 판단</a><a href='#history'>기록</a><a href='#report'>성적표</a></nav>"
            f"<section id='now'>{body_now}</section><section id='history'>{history_section(st)}</section>"
            f"<section id='report'>{report_section(st, cfg)}</section>"
            "<footer>15분봉 마감마다 새로 계산하고, 이 페이지는 1분마다 새로고침돼요. 주문은 내지 않아요.</footer>"
            f"</main><script>{JS}</script></body></html>")


def api_all(st, cfg):
    """btc-chart 사이트가 그리는 데 필요한 것 전부"""
    hist = []
    for r in st.recent(48):
        hist.append({k: r[k] for k in ("id", "t", "side", "p", "ev", "label", "r_net", "alerted", "took", "my_r")})
    return {"view": st.get("latest_view"), "error": st.get("latest_error"), "history": hist,
            "report": report_data(st, cfg), "now": int(time.time() * 1000), "version": _ver()}


def _ver():
    from .update import local_version
    return local_version()


# ---------------------------------------------------------------- 서버
def make_handler(db_path, cfg):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlparse(self.path).path
            st = Store(db_path)
            try:
                if path == "/":
                    self._send(200, page(st, cfg))
                elif path == "/api/state":
                    self._send(200, json.dumps(st.get("latest_view"), ensure_ascii=False),
                               "application/json; charset=utf-8")
                elif path == "/api/all":
                    self._send(200, json.dumps(api_all(st, cfg), ensure_ascii=False),
                               "application/json; charset=utf-8")
                else:
                    self._send(404, "없는 페이지예요")
            except Exception as ex:  # noqa
                self._send(500, f"<pre>페이지를 만들다 오류가 났어요: {e(ex)}</pre>")
            finally:
                st.db.close()

        def do_POST(self):
            if urlparse(self.path).path == "/api/mark":
                return self._api_mark()
            if urlparse(self.path).path != "/mark":
                return self._send(404, "")
            n = int(self.headers.get("Content-Length") or 0)
            f = {k: v[0] for k, v in parse_qs(self.rfile.read(min(n, 4096)).decode("utf-8")).items()}
            if f.get("token") != TOKEN:
                return self._send(403, "페이지를 새로고침한 뒤 다시 눌러 주세요.")
            st = Store(db_path)
            try:
                sid, act = int(f.get("id", "0")), f.get("act")
                if act in ("took", "skip"):
                    st.mark(sid, took=act)
                elif act == "r":
                    try:
                        st.mark(sid, took="took", my_r=float(f.get("r", "").replace("R", "").strip()))
                    except ValueError:
                        pass
            finally:
                st.db.close()
            self._send(303, "", extra={"Location": "/#history"})

        def _api_mark(self):
            """btc-chart 사이트(매매일지 수집기 중계)용. 브라우저가 다른 사이트에서 몰래 보낼 수 없게
            사용자 정의 머리말 X-Judge가 있어야 받음."""
            if self.headers.get("X-Judge") != "1":
                return self._send(403, '{"error":"forbidden"}', "application/json; charset=utf-8")
            n = int(self.headers.get("Content-Length") or 0)
            try:
                f = json.loads(self.rfile.read(min(n, 4096)).decode("utf-8") or "{}")
                sid, act = int(f.get("id", 0)), f.get("act")
            except (ValueError, TypeError):
                return self._send(400, '{"error":"bad request"}', "application/json; charset=utf-8")
            st = Store(db_path)
            try:
                if act in ("took", "skip"):
                    st.mark(sid, took=act)
                elif act == "r":
                    st.mark(sid, took="took", my_r=float(f.get("r")))
                else:
                    return self._send(400, '{"error":"bad act"}', "application/json; charset=utf-8")
            except (ValueError, TypeError):
                return self._send(400, '{"error":"bad r"}', "application/json; charset=utf-8")
            finally:
                st.db.close()
            self._send(200, '{"ok":true}', "application/json; charset=utf-8")
    return H


def start(db_path, cfg, block=False):
    host, port = cfg.get("web_host", "127.0.0.1"), int(cfg.get("web_port", 8765))
    try:
        srv = ThreadingHTTPServer((host, port), make_handler(db_path, cfg))
    except OSError as ex:
        print(f"[웹] {port}번 포트를 열지 못했어요({ex}). 이미 켜져 있거나 다른 프로그램이 쓰는 중이에요.", flush=True)
        return None
    print(f"[웹] 판단 페이지: http://localhost:{port}", flush=True)
    if block:
        srv.serve_forever()
    else:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
