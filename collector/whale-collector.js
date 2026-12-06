// 고래 체결 수집기: 바이낸스·OKX·바이비트 선물 + 코인베이스 현물의 큰 시장가 체결을 1분 단위로 모아 HTTP로 내줌
// 실행: node whale-collector.js   (Node 22 이상, 설치할 패키지 없음)
//       또는 journal-collector.js와 같은 폴더에 두면 매매일지 수집기가 불러서 같은 포트(8788)로 /whale을 내줌
// 주소: GET /whale?since=<ms>  →  { tiers:[...], rows:[[분 시각, 선물 매수×단계, 선물 매도×단계, 현물 매수×단계, 현물 매도×단계], ...] }
//       (예전 형식 14칸 = 선물·현물 합친 매수·매도는 재시작 전 기록에만 남을 수 있음. 사이트는 둘 다 읽음)
//       GET /health           →  { ok, minutes, connected:{...} }
//       GET /whale?kind=size&since=<ms> → { edges:[100,1e3,1e4,1e5,1e6], rows:[[분 시각, 선물 매수×6, 선물 매도×6, 현물 매수×6, 현물 매도×6], ...] }
//         크기별 CVD: 체결 하나의 금액 구간별(누적 아님) $100~1K·1K~10K·10K~100K·100K~1M·1M+ + 마지막 칸은 전체(모든 금액). 매매일지 수집기가 /whale을 그대로 넘겨 주므로 그쪽은 고칠 필요 없음
'use strict';
const http = require('http'), fs = require('fs'), path = require('path');

const PORT = +process.env.PORT || 8787;
const FILE = path.join(__dirname, 'whale-data.json');
const KEEP = 3 * 864e5;                                  // 3일치 보관
const WH_T = [50e3, 100e3, 250e3, 500e3, 1e6, 2.5e6, 5e6]; // 사이트와 같은 기준 금액 단계 ($)
const N = WH_T.length;

const SZ_E = [100, 1e3, 1e4, 1e5, 1e6], SZN = SZ_E.length + 1;   // 크기별 CVD 구간 경계 ($) + 전체 칸
const SZFILE = path.join(__dirname, 'size-data.json');
const sz = new Map();   // 분 시각 → [선물 매수×6, 선물 매도×6, 현물 매수×6, 현물 매도×6]
const m = new Map();   // 분 시각 → [선물 매수…, 선물 매도…, 현물 매수…, 현물 매도…] (단계별)
const conn = { binance:false, okx:false, bybit:false, coinbase:false };

// 저장해 둔 기록 불러오기 (재시작해도 이어서)
try { for (const [t, ...v] of JSON.parse(fs.readFileSync(FILE, 'utf8'))) if (t > Date.now() - KEEP && (v.length === N * 2 || v.length === N * 4)) m.set(t, v); } catch (e) {}

try { for (const [t, ...v] of JSON.parse(fs.readFileSync(SZFILE, 'utf8'))) if (t > Date.now() - KEEP && v.length === SZN * 4) sz.set(t, v); } catch (e) {}
const szMin = t => { const k = Math.floor(t / 60000) * 60000; let v = sz.get(k); if (!v) { v = new Array(SZN * 4).fill(0); sz.set(k, v); } return v; };
const minute = t => { const k = Math.floor(t / 60000) * 60000; let v = m.get(k); if (!v || v.length < N * 4) { v = v ? v.concat(new Array(N * 2).fill(0)) : new Array(N * 4).fill(0); m.set(k, v); } return v; };
function add(t, usd, buy, spot) {
  if (!(usd > 0) || !(t > 0)) return;
  const so = (spot ? SZN * 2 : 0) + (buy ? 0 : SZN), w = szMin(t); let b = -1; for (let i = 0; i < SZ_E.length && usd >= SZ_E[i]; i++) b = i;
  if (b >= 0) w[so + b] += usd; w[so + SZN - 1] += usd;   // 구간 칸(100달러 미만은 구간 없음) + 전체 칸
  if (usd < WH_T[0]) return;
  const v = minute(t), off = (spot ? N * 2 : 0) + (buy ? 0 : N);
  for (let i = 0; i < N && usd >= WH_T[i]; i++) v[off + i] += usd;
}

// 끊기면 다시 붙는 웹소켓 (Node 22 기본 WebSocket)
function stream(name, url, onOpen, onMsg, pingMs, pingMsg) {
  let ws, ping;
  const go = () => {
    ws = new WebSocket(url);
    ws.onopen = () => { conn[name] = true; onOpen && onOpen(ws); if (pingMs) ping = setInterval(() => { try { ws.send(pingMsg); } catch (e) {} }, pingMs); log(`${name} 연결됨`); };
    ws.onmessage = ev => { let d; try { d = JSON.parse(ev.data); } catch (e) { return; } try { onMsg(d); } catch (e) {} };
    ws.onclose = () => { conn[name] = false; clearInterval(ping); setTimeout(go, 3000); };
    ws.onerror = () => { try { ws.close(); } catch (e) {} };
  };
  go();
}
const log = s => console.log(new Date().toISOString().slice(0, 19), s);

stream('binance', 'wss://fstream.binance.com/ws/btcusdt@aggTrade', null,
  d => add(+d.T, +d.p * +d.q, !d.m));                                   // m=true → 시장가 매도
stream('okx', 'wss://ws.okx.com:8443/ws/v5/public',
  ws => ws.send(JSON.stringify({ op:'subscribe', args:[{ channel:'trades', instId:'BTC-USDT-SWAP' }] })),
  d => { if (d.arg && d.arg.channel === 'trades' && d.data) for (const x of d.data) add(+x.ts, +x.px * +x.sz * 0.01, x.side === 'buy'); },   // 1계약 = 0.01 BTC
  25000, 'ping');
stream('bybit', 'wss://stream.bybit.com/v5/public/linear',
  ws => ws.send(JSON.stringify({ op:'subscribe', args:['publicTrade.BTCUSDT'] })),
  d => { if (d.topic === 'publicTrade.BTCUSDT' && d.data) for (const x of d.data) add(+x.T, +x.p * +x.v, x.S === 'Buy'); },
  20000, '{"op":"ping"}');
stream('coinbase', 'wss://ws-feed.exchange.coinbase.com',
  ws => ws.send(JSON.stringify({ type:'subscribe', product_ids:['BTC-USD'], channels:['matches'] })),
  d => { if (d.type === 'match' && d.product_id === 'BTC-USD') add(Date.parse(d.time), +d.price * +d.size, d.side === 'sell', true); });   // side = 지정가 쪽, 현물 칸에 따로

// 바이낸스에 붙어 있는 동안은 큰 체결이 없어도 그 분을 '0'으로 기록 (빈 구간과 구분)
setInterval(() => { if (conn.binance){ minute(Date.now()); szMin(Date.now()); } }, 10000);

// 1분마다 오래된 것 정리 + 파일로 저장
setInterval(() => {
  const lim = Date.now() - KEEP, out = [];
  for (const [t, v] of m) { if (t < lim) m.delete(t); else out.push([t, ...v.map(Math.round)]); }
  out.sort((a, b) => a[0] - b[0]);
  fs.writeFile(FILE + '.tmp', JSON.stringify(out), e => { if (!e) fs.rename(FILE + '.tmp', FILE, () => {}); });
  const o2 = []; for (const [t, v] of sz) { if (t < lim) sz.delete(t); else o2.push([t, ...v.map(Math.round)]); }
  o2.sort((a, b) => a[0] - b[0]);
  fs.writeFile(SZFILE + '.tmp', JSON.stringify(o2), e => { if (!e) fs.rename(SZFILE + '.tmp', SZFILE, () => {}); });
}, 60000);

// /whale·/health(또는 /whale/health) 응답. 매매일지 수집기가 require해서 같은 포트로 내줄 때도 이 함수를 씀
function handle(u, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  if (u.pathname === '/whale' && u.searchParams.get('kind') === 'size') {
    const since = +u.searchParams.get('since') || 0, rows = [];
    for (const [t, v] of sz) if (t >= since) rows.push([t, ...v.map(Math.round)]);
    rows.sort((a, b) => a[0] - b[0]);
    res.end(JSON.stringify({ edges:SZ_E, rows }));
  } else if (u.pathname === '/whale') {
    const since = +u.searchParams.get('since') || 0, rows = [];
    for (const [t, v] of m) if (t >= since) rows.push([t, ...v.map(Math.round)]);
    rows.sort((a, b) => a[0] - b[0]);
    res.end(JSON.stringify({ tiers:WH_T, rows }));
  } else if (u.pathname === '/health' || u.pathname === '/whale/health') {
    res.end(JSON.stringify({ ok:true, minutes:m.size, sizeMinutes:sz.size, connected:conn }));
  } else { res.statusCode = 404; res.end('{"error":"not found"}'); }
}
if (require.main === module) http.createServer((req, res) => handle(new URL(req.url, 'http://x'), res)).listen(PORT, () => log(`수집기 시작: http://localhost:${PORT}/health`));
else { module.exports = { handle }; log('고래 수집 시작 (매매일지 수집기 안에서)'); }
