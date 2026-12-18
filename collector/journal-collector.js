// 매매기록 수집기: OKX 선물(무기한·만기) 포지션 기록을 24시간 모아 두고, 매매일지 화면(journal.html)에 내줌
// 실행: node journal-collector.js   (Node 22 이상, 설치할 패키지 없음, 윈도우·리눅스 모두)
// 설정: 같은 폴더의 journal.env (깃에 올라가지 않음)
//   OKX_KEY=...  OKX_SECRET=...  OKX_PASS=...   ← OKX에서 "읽기" 권한만 켠 API 키
//   VIEW_TOKEN=...                               ← 화면에서 기록을 볼 때 쓰는 비밀번호 (비워 두면 처음 실행 때 자동으로 만들어 적음)
//   PORT=8788 (선택)
// 주소 (모두 Authorization: Bearer <VIEW_TOKEN> 필요, /journal/health만 예외)
//   GET /journal?seed=N   → seed(포지션 계산기 시드)가 있으면 journal-capital.json에 기억
//                         → { closed:[...], open:[...], equity:[[ms, 총자산 USD], ...], updated, connected, feedback }
//   GET /journal/health   → { ok, closed, open, connected, lastSync }
//   GET /balance          → { usdt, avail, totalEq, t }  트레이딩 계좌 USDT 자산(포지션 계산기 시드 자동 반영용, 1분 기억)
//   GET /whale?since=<ms>, /whale/health → 고래 체결 (같은 폴더에 whale-collector.js가 있을 때, 비밀번호 필요 없음)
//   GET /okx/oi?period=5m|15m|1H&end=<ms>&limit=<=100 → OKX BTC-USDT-SWAP 미결제약정 기록 중계 (청산 지도용. OKX가 브라우저 요청을 막아서, 비밀번호 필요 없음)
//   GET /judge, POST /judge/mark → 같은 PC의 단타 판단 프로그램(btc_judge, http://127.0.0.1:JUDGE_PORT, 기본 8765) 중계 (judge.html용, 비밀번호 필요)
'use strict';
const http = require('http'), fs = require('fs'), path = require('path'), crypto = require('crypto');

// ---------- 설정 읽기 ----------
const ENV = {};
try {
  for (const line of fs.readFileSync(path.join(__dirname, 'journal.env'), 'utf8').split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z_]+)\s*=\s*(.*?)\s*$/);
    if (m) ENV[m[1]] = m[2].replace(/^['"]|['"]$/g, '');
  }
} catch (e) {}
const cfg = k => process.env[k] || ENV[k] || '';
const KEY = cfg('OKX_KEY'), SECRET = cfg('OKX_SECRET'), PASS = cfg('OKX_PASS');
let TOKEN = cfg('VIEW_TOKEN');
if (!TOKEN) {                    // 보기 비밀번호가 없으면 여기서 만들어 journal.env 끝에 적어 둠
  TOKEN = crypto.randomBytes(16).toString('hex');
  try { fs.appendFileSync(path.join(__dirname, 'journal.env'), `\nVIEW_TOKEN=${TOKEN}\n`); console.log('보기 비밀번호(VIEW_TOKEN)를 만들어 journal.env 맨 아래에 적었어요.'); } catch (e) {}
}
const PORT = +cfg('PORT') || 8788;
const JUDGE = 'http://127.0.0.1:' + (+cfg('JUDGE_PORT') || 8765);   // btc_judge(judge.py run)가 켜 두는 판단 페이지
const REST = cfg('OKX_REST') || 'https://www.okx.com';
const WSURL = cfg('OKX_WS') || 'wss://ws.okx.com:8443/ws/v5/private';
const ORIGINS = ['https://9ggo.github.io', 'http://localhost', 'http://127.0.0.1'];
if (!KEY || !SECRET || !PASS || !TOKEN || TOKEN.length < 12) {
  console.error('journal.env에 OKX_KEY·OKX_SECRET·OKX_PASS·VIEW_TOKEN(12자 이상)을 넣어 주세요.');
  process.exit(1);
}

const FILE = path.join(__dirname, 'journal-data.json');
const log = s => console.log(new Date().toISOString().slice(0, 19), s);
// 같은 폴더에 whale-collector.js가 있으면 고래 체결도 같이 모아 /whale로 내줌 (공개 시장 데이터라 비밀번호 없이)
let whale = null;
try { whale = require('./whale-collector.js'); } catch (e) { log('whale-collector.js 없음: 고래 수집은 건너뜀'); }

// ---------- 저장소 ----------
// closed: 포지션 한 번(열고 닫기까지) = OKX positions-history 한 줄. 키 = posId|cTime
//   (OKX는 일부만 닫으면 type 1로 두었다가 다 닫으면 같은 줄을 type 2로 고침 → 열린 시각으로 묶어 덮어씀.
//    단방향 모드에서는 posId가 다음 포지션에도 그대로 쓰여서 posId만으로는 못 묶음)
// equity: 1시간마다 총자산(USD) 스냅숏 — 입출금도 섞이니 참고용
// fills: 체결 한 건 = OKX fills-history 한 줄. 키 = billId. 메이커(M)/테이커(T) 구분이 여기에만 있음
let db = { closed: {}, equity: [], fills: {}, lastSync: 0 };
try { db = Object.assign(db, JSON.parse(fs.readFileSync(FILE, 'utf8'))); } catch (e) {}
const open = new Map();          // instId|posSide|mgnMode → 지금 열린 포지션 (웹소켓 실시간)
const conn = { ws: false, rest: false };
let dirty = false;
function save() {
  if (!dirty) return; dirty = false;
  fs.writeFile(FILE + '.tmp', JSON.stringify(db), e => { if (!e) fs.rename(FILE + '.tmp', FILE, () => {}); });
}
setInterval(save, 10000);

// ---------- 계약 크기 (1계약이 몇 BTC인지 등) ----------
const ctVal = {};                // instId → { v: ctVal, ccy: ctValCcy, type: linear/inverse }
async function loadInstruments() {
  for (const t of ['SWAP', 'FUTURES']) {
    try {
      const r = await fetch(`${REST}/api/v5/public/instruments?instType=${t}`).then(r => r.json());
      for (const x of r.data || []) ctVal[x.instId] = { v: +x.ctVal, ccy: x.ctValCcy, type: x.ctType };
    } catch (e) { log(`상품 정보 실패: ${e.message}`); }
  }
}
// 계약 크기를 모르는 상품은 그 자리에서 하나씩 받아 옴 (시작 때 상품 정보를 못 받았거나 새 상품일 때)
async function ensureCt(list) {
  const miss = [...new Map(list.filter(x => x.instId && !ctVal[x.instId]).map(x => [x.instId, x.instType])).entries()];
  for (const [id, t] of miss) {
    try {
      const r = await fetch(`${REST}/api/v5/public/instruments?instType=${t || 'SWAP'}&instId=${id}`).then(r => r.json());
      for (const x of r.data || []) ctVal[x.instId] = { v: +x.ctVal, ccy: x.ctValCcy, type: x.ctType };
      if (!ctVal[id]) log(`계약 크기 없음: ${id}`);
    } catch (e) { log(`계약 크기 받기 실패 ${id}: ${e.message}`); }
  }
}

// ---------- 서명한 REST 요청 ----------
async function okx(p) {
  const ts = new Date().toISOString();
  const sign = crypto.createHmac('sha256', SECRET).update(ts + 'GET' + p).digest('base64');
  const r = await fetch(REST + p, { headers: {
    'OK-ACCESS-KEY': KEY, 'OK-ACCESS-SIGN': sign, 'OK-ACCESS-TIMESTAMP': ts, 'OK-ACCESS-PASSPHRASE': PASS,
    'Content-Type': 'application/json' } });
  const j = await r.json();
  if (j.code !== '0') throw new Error(`${p} → ${j.code} ${j.msg}`);
  return j.data;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

// 포지션 기록 정리: 화면에 필요한 값만, 숫자로
function norm(x) {
  const c = ctVal[x.instId] || {};
  const qty = +x.closeTotalPos || 0;                         // 닫은 수량(계약)
  // 기초자산 수량: 선형(USDT) = 계약×ctVal, 인버스(USD) = 계약×ctVal÷가격. 계약 크기를 모르면 0 대신 null(화면이 가격 손익으로 되살림)
  const base = !c.v ? null : c.type === 'inverse' ? qty * c.v / (+x.openAvgPx || 1) : qty * c.v;
  return {
    id: `${x.posId}|${x.cTime}`, posId: x.posId, inst: x.instId, instType: x.instType,
    dir: x.direction || (x.posSide === 'short' ? 'short' : 'long'), mode: x.mgnMode, lev: +x.lever || 0,
    type: +x.type || 0,                                      // 1 일부 청산, 2 전부 청산, 3 강제 청산, 4 일부 강제 청산, 5 ADL
    open: +x.openAvgPx || 0, close: +x.closeAvgPx || 0, qty, base, maxQty: +x.openMaxPos || 0,
    pnl: +x.pnl || 0,                                        // 가격 차이로 번 돈
    fee: +x.fee || 0, funding: +x.fundingFee || 0, liq: +x.liqPenalty || 0,
    real: +x.realizedPnl || 0,                               // 실현손익 = pnl + 수수료 + 펀딩비 + 강제청산 수수료
    ratio: +x.pnlRatio || 0, ccy: x.ccy || '', t0: +x.cTime, t1: +x.uTime,
  };
}

// 포지션 기록 받기. full=true면 OKX가 주는 최근 3개월을 전부, 아니면 새로 생긴 것까지만
let syncing = null;
function syncHistory(full) {
  if (syncing) return syncing;
  syncing = (async () => {
    let after = '', added = 0;
    for (let page = 0; page < 200; page++) {
      const q = `/api/v5/account/positions-history?limit=100${after ? `&after=${after}` : ''}`;
      const rows = await okx(q);
      await ensureCt(rows);
      let known = 0;
      for (const x of rows) {
        const r = norm(x);
        if (db.closed[r.id]) { known++; if (JSON.stringify(db.closed[r.id]) === JSON.stringify(r)) continue; }
        else added++;
        db.closed[r.id] = r; dirty = true; mkCache = null;
      }
      if (rows.length < 100 || (!full && known === rows.length)) break;
      after = rows[rows.length - 1].uTime;
      await sleep(250);                                      // 요청 제한(2초에 10번) 아래로
    }
    db.lastSync = Date.now(); conn.rest = true; dirty = true;
    if (added) log(`포지션 기록 ${added}건 추가 (모두 ${Object.keys(db.closed).length}건)`);
  })().catch(e => { conn.rest = false; log(`포지션 기록 실패: ${e.message}`); }).finally(() => { syncing = null; });
  return syncing;
}

// ---------- 체결 내역 (메이커/테이커) ----------
// OKX fills-history: 최근 3개월, 체결마다 execType(M 메이커 / T 테이커). full=true면 3개월 전부, 아니면 새로 생긴 것까지만
let fillSyncing = null, mkCache = null;
function syncFills(full) {
  if (fillSyncing) return fillSyncing;
  fillSyncing = (async () => {
    let added = 0;
    for (const t of ['SWAP', 'FUTURES']) {
      let after = '';
      for (let page = 0; page < 300; page++) {
        const rows = await okx(`/api/v5/trade/fills-history?instType=${t}&limit=100${after ? `&after=${after}` : ''}`);
        let known = 0;
        for (const x of rows) {
          if (db.fills[x.billId]) { known++; continue; }
          db.fills[x.billId] = { ts: +x.fillTime || +x.ts, inst: x.instId, side: x.side, posSide: x.posSide, px: +x.fillPx, sz: +x.fillSz, fee: +x.fee || 0, ex: x.execType || '' };
          added++;
        }
        if (rows.length < 100 || (!full && known === rows.length)) break;
        after = rows[rows.length - 1].billId;
        await sleep(250);                                    // 요청 제한(2초에 10번) 아래로
      }
    }
    const old = Date.now() - 120 * 864e5;                    // 4달 지난 체결은 버림 (포지션 기록에 이미 합계가 있음)
    for (const k in db.fills) if (db.fills[k].ts < old) delete db.fills[k];
    if (added) { dirty = true; mkCache = null; log(`체결 ${added}건 추가`); }
  })().catch(e => log(`체결 내역 실패: ${e.message}`)).finally(() => { fillSyncing = null; });
  return fillSyncing;
}
// 포지션마다 진입·청산 체결 중 메이커 비율(금액 기준, 0~1). 체결을 못 찾으면 없음
//   양방향 모드: posSide가 long/short. 롱 = 매수로 열고 매도로 닫음, 숏은 반대
//   진입 체결은 [열린 시각−2초, 닫힌 시각) 안, 청산 체결은 (열린 시각, 닫힌 시각+2초] 안 (바로 다음 포지션 진입이 섞이지 않게)
function makerShares() {
  if (mkCache) return mkCache;
  const by = new Map();
  for (const f of Object.values(db.fills)) { const k = f.inst; if (!by.has(k)) by.set(k, []); by.get(k).push(f); }
  mkCache = {};
  for (const r of Object.values(db.closed)) {
    const list = by.get(r.inst); if (!list) continue;
    const L = r.dir === 'long', o = [0, 0], c = [0, 0];
    for (const f of list) {
      if (f.posSide !== 'net' && f.posSide !== r.dir) continue;
      const isOpen = L ? f.side === 'buy' : f.side === 'sell', v = f.px * f.sz;
      if (isOpen && f.ts >= r.t0 - 2000 && f.ts < r.t1) { o[1] += v; if (f.ex === 'M') o[0] += v; }
      else if (!isOpen && f.ts > r.t0 && f.ts <= r.t1 + 2000) { c[1] += v; if (f.ex === 'M') c[0] += v; }
    }
    if (o[1] || c[1]) mkCache[r.id] = [o[1] ? +(o[0] / o[1]).toFixed(2) : null, c[1] ? +(c[0] / c[1]).toFixed(2) : null];
  }
  return mkCache;
}

// 열린 포지션 (웹소켓이 끊겼을 때 대비해 REST로도 맞춤)
const rawOpen = new Map();       // 받은 원본을 합쳐 둠 (일부 칸만 오는 경우 대비)
function setOpen(x) {
  const k = `${x.instId}|${x.posSide}|${x.mgnMode}`;
  if (!(+x.pos)) { open.delete(k); rawOpen.delete(k); return; }
  x = Object.assign({}, rawOpen.get(k), Object.fromEntries(Object.entries(x).filter(([, v]) => v !== '' && v != null)));
  rawOpen.set(k, x);
  const c = ctVal[x.instId] || {}, pos = +x.pos;
  const posSide = x.posSide === 'net' ? (pos < 0 ? 'short' : 'long') : x.posSide;
  open.set(k, {
    inst: x.instId, dir: posSide, mode: x.mgnMode, lev: +x.lever || 0, qty: Math.abs(pos),
    base: c.type === 'inverse' ? Math.abs(pos) * (c.v || 0) / (+x.avgPx || 1) : Math.abs(pos) * (c.v || 0),
    avg: +x.avgPx || 0, mark: +x.markPx || +x.last || 0, liqPx: +x.liqPx || 0,
    upl: +x.upl || 0, uplRatio: +x.uplRatio || 0, fee: +x.fee || 0, funding: +x.fundingFee || 0,
    real: +x.realizedPnl || 0, margin: +x.margin || +x.imr || 0, ccy: x.ccy || '', t0: +x.cTime, t1: +x.uTime,
  });
}
async function syncOpen() {
  try {
    const rows = await okx('/api/v5/account/positions');
    await ensureCt(rows);
    const seen = new Set();
    for (const x of rows) if (x.instType === 'SWAP' || x.instType === 'FUTURES') { setOpen(x); seen.add(`${x.instId}|${x.posSide}|${x.mgnMode}`); }
    for (const k of [...open.keys()]) if (!seen.has(k)) { open.delete(k); rawOpen.delete(k); }
  } catch (e) { log(`열린 포지션 실패: ${e.message}`); }
}

// 총자산 스냅숏 (1시간마다)
async function snapEquity() {
  try {
    const [b] = await okx('/api/v5/account/balance');
    const eq = +b.totalEq;
    if (eq > 0) { db.equity.push([Date.now(), Math.round(eq * 100) / 100]); dirty = true; }
    if (db.equity.length > 24 * 365 * 3) db.equity.splice(0, db.equity.length - 24 * 365 * 3);
  } catch (e) { log(`자산 조회 실패: ${e.message}`); }
}

// ---------- 실시간 웹소켓 ----------
// positions: 열린 포지션 손익이 계속 들어옴 / orders: 체결 → 청산이면 바로 포지션 기록을 다시 받음
let refreshTimer = null;
function soonSync() { clearTimeout(refreshTimer); refreshTimer = setTimeout(() => { syncHistory(false); syncFills(false); }, 2500); }
function startWS() {
  let ws, ping, alive = 0;
  const go = () => {
    ws = new WebSocket(WSURL);
    ws.onopen = () => {
      const ts = String(Math.floor(Date.now() / 1000));
      const sign = crypto.createHmac('sha256', SECRET).update(ts + 'GET' + '/users/self/verify').digest('base64');
      ws.send(JSON.stringify({ op: 'login', args: [{ apiKey: KEY, passphrase: PASS, timestamp: ts, sign }] }));
      ping = setInterval(() => { try { ws.send('ping'); } catch (e) {} if (Date.now() - alive > 70000) try { ws.close(); } catch (e) {} }, 25000);
      alive = Date.now();
    };
    ws.onmessage = ev => {
      alive = Date.now();
      if (ev.data === 'pong') return;
      let d; try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (d.event === 'login') {
        if (d.code !== '0') { log(`웹소켓 로그인 실패: ${d.code} ${d.msg}`); return; }
        conn.ws = true; log('웹소켓 로그인됨');
        ws.send(JSON.stringify({ op: 'subscribe', args: [
          { channel: 'positions', instType: 'ANY' },
          { channel: 'orders', instType: 'ANY' } ] }));
        syncOpen(); soonSync();                               // 끊긴 동안 생긴 일 채우기
      } else if (d.event === 'error') {
        log(`웹소켓 오류: ${d.code} ${d.msg}`);
      } else if (d.arg && d.data) {
        if (d.arg.channel === 'positions') {
          for (const x of d.data) if (x.instType === 'SWAP' || x.instType === 'FUTURES') setOpen(x);
        } else if (d.arg.channel === 'orders') {
          for (const x of d.data) if ((x.instType === 'SWAP' || x.instType === 'FUTURES') && +x.fillSz > 0 && (+x.fillPnl !== 0 || x.reduceOnly === 'true')) soonSync();
        }
      }
    };
    ws.onclose = () => { conn.ws = false; clearInterval(ping); setTimeout(go, 5000); };
    ws.onerror = () => { try { ws.close(); } catch (e) {} };
  };
  go();
}

// ---------- HTTP ----------
function authed(req) {
  const h = req.headers.authorization || '';
  const got = Buffer.from(h.startsWith('Bearer ') ? h.slice(7) : '');
  const want = Buffer.from(TOKEN);
  return got.length === want.length && crypto.timingSafeEqual(got, want);
}
const CAP_FILE = path.join(__dirname, 'journal-capital.json');   // 포지션 계산기 시드(화면이 ?seed=로 보냄) → 피드백 예약 작업의 기준 자금
let CAP = {}; try { CAP = JSON.parse(fs.readFileSync(CAP_FILE, 'utf8')); } catch (e) {}
const fails = new Map();         // IP → [실패 횟수, 첫 실패 시각] (비밀번호 마구 넣기 막기)
// 청산 지도(liqmap.html)용 OKX 미결제약정 중계: 공개 데이터, 같은 요청은 20초 동안 기억해 OKX 호출을 줄임
const okxCache = new Map();
async function okxOI(u, res){
  const per = u.searchParams.get('period') || '5m', end = u.searchParams.get('end') || '', lim = Math.min(100, Math.max(1, +u.searchParams.get('limit') || 100));
  if (!['5m', '15m', '1H'].includes(per) || (end && !/^\d{10,14}$/.test(end))) { res.statusCode = 400; return res.end('{"error":"bad params"}'); }
  const q = `instId=BTC-USDT-SWAP&period=${per}&limit=${lim}` + (end ? `&end=${end}` : '');
  const c = okxCache.get(q);
  if (c && Date.now() - c.t < 20e3) return res.end(c.body);
  try {
    const body = await fetch(`${REST}/api/v5/rubik/stat/contracts/open-interest-history?${q}`).then(r => r.text());
    okxCache.set(q, { t: Date.now(), body });
    if (okxCache.size > 300) okxCache.delete(okxCache.keys().next().value);
    res.end(body);
  } catch (e) { res.statusCode = 502; res.end(JSON.stringify({ error: String(e.message || e) })); }
}
// 포지션 계산기 시드: 트레이딩 계좌 USDT 자산(eq = 잔고 + 미실현 손익, 격리 증거금 포함). 같은 값은 60초 기억
let balC = null;
async function balance(res){
  try {
    if (!balC || Date.now() - balC.t > 60e3) {
      const [b] = await okx('/api/v5/account/balance?ccy=USDT');
      const d = (b.details || []).find(x => x.ccy === 'USDT') || {};
      balC = { usdt: +d.eq || 0, avail: +(d.availEq || d.availBal) || 0, totalEq: +b.totalEq || 0, t: Date.now() };
    }
    res.end(JSON.stringify(balC));
  } catch (e) { res.statusCode = 502; res.end(JSON.stringify({ error: String(e.message || e) })); }
}
// 단타 판단 프로그램 중계: 사이트(judge.html)는 이 수집기 주소·비밀번호로 받고, 수집기는 같은 PC의 btc_judge에 물어봄
async function judge(req, res, u){
  try {
    let r;
    if (u.pathname === '/judge/mark') {
      if (req.method !== 'POST') { res.statusCode = 405; return res.end('{"error":"POST only"}'); }
      let body = ''; for await (const c of req) { body += c; if (body.length > 4096) break; }
      r = await fetch(JUDGE + '/api/mark', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Judge': '1' }, body });
    } else r = await fetch(JUDGE + '/api/all');
    res.statusCode = r.status; res.end(await r.text());
  } catch (e) { res.statusCode = 502; res.end(JSON.stringify({ error: 'judge offline', detail: String(e.message || e) })); }
}
http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  const origin = req.headers.origin || '';
  if (ORIGINS.some(o => origin === o || origin.startsWith(o + ':'))) {
    res.setHeader('Access-Control-Allow-Origin', origin);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Headers', 'Authorization, Content-Type');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    if (req.headers['access-control-request-private-network']) res.setHeader('Access-Control-Allow-Private-Network', 'true');   // 크롬: 공개 사이트 → 내 PC(Tailscale) 요청 허용
  }
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  if (req.method === 'OPTIONS') { res.statusCode = 204; return res.end(); }
  if (whale && (u.pathname === '/whale' || u.pathname === '/whale/health')) return whale.handle(u, res);
  if (u.pathname === '/okx/oi') return okxOI(u, res);
  if (u.pathname === '/journal/health') {
    return res.end(JSON.stringify({ ok: true, closed: Object.keys(db.closed).length, open: open.size, connected: conn, lastSync: db.lastSync }));
  }
  if (u.pathname !== '/journal' && u.pathname !== '/balance' && u.pathname !== '/judge' && u.pathname !== '/judge/mark') { res.statusCode = 404; return res.end('{"error":"not found"}'); }
  const ip = (req.headers['x-forwarded-for'] || '').split(',').pop().trim() || req.socket.remoteAddress;   // 맨 끝 = Caddy가 붙인 실제 IP
  const f = fails.get(ip);
  if (f && f[0] >= 10 && Date.now() - f[1] < 15 * 60e3) { res.statusCode = 429; return res.end('{"error":"too many attempts"}'); }
  if (!authed(req)) {
    const g = f && Date.now() - f[1] < 15 * 60e3 ? f : [0, Date.now()];
    g[0]++; fails.set(ip, g);
    res.statusCode = 401; return res.end('{"error":"unauthorized"}');
  }
  fails.delete(ip);
  if (u.pathname === '/balance') return balance(res);
  if (u.pathname === '/judge' || u.pathname === '/judge/mark') return judge(req, res, u);
  const sd = Math.round(+u.searchParams.get('seed'));
  if (sd >= 100 && sd <= 1e8 && sd !== CAP.capital) { CAP = { capital: sd, updated: Date.now() }; fs.writeFile(CAP_FILE, JSON.stringify(CAP), () => {}); }
  const mk = makerShares();
  const closed = Object.values(db.closed).sort((a, b) => a.t1 - b.t1).map(r => mk[r.id] ? Object.assign({}, r, { mk: mk[r.id] }) : r);
  let feedback = null;            // 같은 폴더 journal-feedback.json(손으로 쓴 피드백, 깃에 올리지 않음)이 있으면 같이 내줌
  try { feedback = JSON.parse(fs.readFileSync(path.join(__dirname, 'journal-feedback.json'), 'utf8')); } catch (e) {}
  res.end(JSON.stringify({ closed, open: [...open.values()], equity: db.equity, updated: Date.now(), lastSync: db.lastSync, connected: conn, feedback, capital: CAP.capital || null }));
}).listen(PORT, '127.0.0.1', () => log(`매매기록 수집기 시작: http://localhost:${PORT}/journal/health`));

// ---------- 시작 ----------
(async () => {
  await loadInstruments();
  await syncHistory(true);                                   // 처음 한 번: 최근 3개월 전부
  await syncFills(true);
  await syncOpen();
  await snapEquity();
  startWS();
  setInterval(() => syncHistory(false), 60e3);               // 웹소켓이 놓친 것 대비, 1분마다
  setInterval(() => syncFills(false), 60e3);
  setInterval(syncOpen, 30e3);
  setInterval(snapEquity, 3600e3);
  setInterval(loadInstruments, 24 * 3600e3);
  setInterval(() => syncHistory(true), 24 * 3600e3);         // 하루 한 번 전체 다시 맞춤
})();
process.on('SIGTERM', () => { dirty = true; save(); setTimeout(() => process.exit(0), 300); });
