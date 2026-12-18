// 일목 대시보드 신호 빈도 세기(수동): index.html의 일목 대시보드 계산(calc·verdict)을 그대로 뽑아
// 지난 DAYS일 동안 1분마다 다시 돌려서, 하루에 '진입 후보'(1분 타이밍까지 다 맞음)와 '칩 노란 테두리'(3분 신호까지 맞음)가 몇 번 나오는지 셈
// 실행: GitHub Actions 'Ichimoku dashboard backtest'(이 파일을 바꿔 푸시하면 돎). 결과는 실행 화면 요약과 로그
// 봉: OKX BTC-USDT-SWAP 무기한 선물 공개 시세(키 필요 없음). 마감된 상위 봉은 실제 봉, 진행 중인 봉은 그때까지의 1분봉으로 만듦(미래 값 안 씀)
// 수수료·펀딩비: OKX 무기한 VIP2 메이커 0.015%·테이커 0.036%(OKX 공지 2026-03-24 게시, 4/8부터. 사용자 등급 VIP2), MAKER·TAKER 환경변수(%)로 바꿀 수 있음. 펀딩비는 OKX 실제 기록
// PC에서 직접: 저장소 폴더에서 `node scripts/ichi_bt.js` (Node 18 이상). DAYS=30 처럼 기간을 줄일 수 있음
const fs = require('fs');
const DAYS = +(process.env.DAYS || 90);
const s = fs.readFileSync(process.env.SRC || 'index.html', 'utf8');
const a = s.indexOf('// ---------- 일목 대시보드'), b = s.indexOf('// ---------- 분할 화면: 오른쪽 위 칸의 칩');
if (a < 0 || b < 0) throw new Error('ichi block not found');
let blk = s.slice(a, b).trim();
if (!blk.endsWith('}')) throw new Error('block end');
blk = blk.slice(0, -1) + ' globalThis.__I = { calc, verdict, setData:d => { data = d; } }; }';
const mk = () => { const e = { style:{}, dataset:{}, classList:{ add(){}, remove(){}, toggle(){}, contains(){ return false; } }, querySelector(){ return mk(); }, querySelectorAll(){ return []; }, addEventListener(){}, appendChild(){}, remove(){}, textContent:'', innerHTML:'' }; return e; };
let simNow = 0, lastPrice = 0;
const RealDate = Date, realNow = Date.now.bind(Date); Date.now = () => simNow;
const IV_MIN = { '1m':1, '3m':3, '5m':5, '15m':15, '30m':30, '1h':60, '2h':120, '4h':240 };
const env = { $:() => mk(), store:{ get(){ return null; }, set(){} }, LL:(k) => k, tr:k => k, indP:() => [9, 26, 52], FAPI:'', SYM:'BTCUSDT', IV_MIN, NQ:true, ST:{},
  nfx:(v, d) => Number(v).toFixed(d), document:{ hidden:true, createElement:mk, body:mk(), addEventListener(){} }, window:{}, addEventListener(){}, setInterval(){}, clearInterval(){}, setTimeout(){}, fetch:null };
/* 조건 조합: near = 1시간 구간 폭(ATR 배수), cost = 왕복 비용 %, sc = 4시간 점수 문턱, w3 = 3분 교차를 찾는 봉 수, w1 = 1분 타이밍 기다리는 봉 수, w5 = 5분 기준선 터치를 찾는 봉 수 */
const BASE = { near:0.3, cost:0.1, sc:3, w3:10, w1:15, w5:6 };
const VAR = [
  ['지금 규칙', {}],
  ['구간 1.0 ATR', { near:1.0, cost:0.04 }],
  ['구간 1.0 + 3분 20봉·1분 30봉', { near:1.0, cost:0.04, w3:20, w1:30 }],
  ['구간 1.0 + 5분 12봉', { near:1.0, cost:0.04, w5:12 }],
  ['구간 1.0 + 4시간 ±2', { near:1.0, cost:0.04, sc:2 }],
  ['구간 1.0 + 4시간 ±2 + 3분 20·1분 30', { near:1.0, cost:0.04, sc:2, w3:20, w1:30 }],
  ['구간 1.5 + 4시간 ±2 + 3분 20·1분 30 + 5분 12', { near:1.5, cost:0.04, sc:2, w3:20, w1:30, w5:12 }],
];
const PATCH = [
  ['near', 'near = h1.at * 0.3', v => 'near = h1.at * ' + v],
  ['cost', 'const D0 = { cost:0.1 }', v => 'const D0 = { cost:' + v + ' }'],
  ['sc', 'score >= 3 && h4.posC > 0 ? 1 : score <= -3 && h4.posC < 0 ? -1 : 0', v => `score >= ${v} && h4.posC > 0 ? 1 : score <= -${v} && h4.posC < 0 ? -1 : 0`],
  ['w3', 'i > s3.c - 10 && i > 0', v => `i > s3.c - ${v} && i > 0`],
  ['w1', "n1 > 15 ? 'expired'", v => `n1 > ${v} ? 'expired'`],
  ['w5', 'for (let i = s5.c - 5; i <= s5.c; i++)', v => `for (let i = s5.c - ${v - 1}; i <= s5.c; i++)`],
];
const mkI = (o) => {
  const P = { ...BASE, ...o }; let code = blk;
  for (const [k, a, f] of PATCH){ if (code.split(a).length !== 2) throw new Error('anchor ' + k); code = code.replace(a, f(P[k])); }
  new Function(...Object.keys(env), `let lastPrice; Object.defineProperty(globalThis, '__lp', { set(v){ lastPrice = v; }, configurable:true }); ${code}`)(...Object.values(env));
  return globalThis.__I;
};
const MS = { '1m':6e4, '3m':18e4, '5m':3e5, '1h':36e5, '4h':144e5 };
const MAKER = +(process.env.MAKER || 0.015) / 100, TAKER = +(process.env.TAKER || 0.036) / 100;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const HOSTS = ['https://www.okx.com', 'https://aws.okx.com', 'https://my.okx.com']; let HOST = null, SRC = 'okx';
async function okx(path){
  let err = '';
  for (let tr = 0; tr < 8; tr++){
    for (const h of HOST ? [HOST] : HOSTS){
      try { const r = await fetch(h + path, { headers:{ 'user-agent':'Mozilla/5.0' } }); const t = await r.text(); let j = null; try { j = JSON.parse(t); } catch (e){}
        if (r.ok && j && j.code === '0'){ HOST = h; return j.data; }
        err = `${h} HTTP ${r.status} ${t.slice(0, 120)}`; } catch (e){ err = `${h} ${e.message}`; }
    }
    await sleep(600 * (tr + 1));
  }
  throw new Error('OKX 데이터를 못 받음: ' + err);
}
const OKBAR = { '1m':'1m', '3m':'3m', '5m':'5m', '1h':'1H', '4h':'4H' };
async function klines(iv, from, to){
  const m = new Map(); let after = to;
  while (after > from){
    const d = await okx(`/api/v5/market/history-candles?instId=BTC-USDT-SWAP&bar=${OKBAR[iv]}&after=${after}&limit=100`);
    if (!d.length) break;
    for (const k of d){ const t = +k[0]; if (t >= from && t + MS[iv] <= to) m.set(t, { t, o:+k[1], h:+k[2], l:+k[3], c:+k[4] }); }
    const nx = +d[d.length - 1][0]; if (nx >= after) break; after = nx; await sleep(110);
  }
  return [...m.values()].sort((x, y) => x.t - y.t);
}
async function fundingHist(from, to){
  const m = new Map(); let after = to;
  while (after > from){
    const d = await okx(`/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&after=${after}&limit=100`);
    if (!d.length) break;
    for (const f of d) m.set(+f.fundingTime, +(f.realizedRate || f.fundingRate));
    const nx = +d[d.length - 1].fundingTime; if (nx >= after) break; after = nx; await sleep(110);
  }
  return [...m.entries()].map(([t, r]) => ({ t, r })).sort((x, y) => x.t - y.t);
}
let FUND = [];
/* 거래 흉내: 진입 = 신호 난 1분봉 종가, 손절 = 대시보드 ★ 손절(없으면 건너뜀). 같은 봉에서 손절·목표가 다 닿으면 손절로 침(보수적). 최대 24시간
   A = 고정 1.5R 목표, B = 대시보드 계획(1차 목표에서 절반, 남은 건 본전 손절 + 3분봉이 3분 기준선 반대로 마감하면 청산)
   청산 종류: tp = 지정가 익절(메이커), sl = 손절 시장가(테이커), mkt = 3분 마감·24시간 끝 시장가(테이커) */
let M = null, K3 = null, KJ3 = null;
function trade(o, j){
  if (!o.pick || !o.tp1) return null;
  const d = o.dir, e = o.p, st = o.pick.v, r = Math.abs(e - st), tA = e + 1.5 * r * d, tp1 = o.tp1.v, t0 = M[j].t + 6e4, g1 = 0.5 * Math.abs(tp1 - e) / r;
  let A = null, B = null, half = false, halfT = 0, bStop = st, i3 = 0, aX = null, bX = null;
  while (i3 < K3.length && K3[i3].t + 18e4 <= t0) i3++;
  for (let k = j + 1; k < M.length && k <= j + 1440; k++){
    const b = M[k], tb = b.t + 6e4, lo = d > 0 ? b.l : -b.h, hi = d > 0 ? b.h : -b.l, S = d > 0 ? st : -st;
    if (A == null){ if (lo <= S){ A = -1; aX = { t:tb, k:'sl' }; } else if (hi >= (d > 0 ? tA : -tA)){ A = 1.5; aX = { t:tb, k:'tp' }; } }
    if (B == null){
      const bs = d > 0 ? bStop : -bStop;
      if (lo <= bs){ B = half ? g1 : -1; bX = half ? [{ f:.5, k:'tp' }, { f:.5, k:'sl', t:tb }] : [{ f:1, k:'sl', t:tb }]; }
      else if (!half && hi >= (d > 0 ? tp1 : -tp1)){ half = true; halfT = tb; bStop = e; }
      if (B == null && half){ while (i3 < K3.length && K3[i3].t + 18e4 <= tb){ if ((K3[i3].c - KJ3[i3]) * d < 0){ B = g1 + 0.5 * (K3[i3].c - e) * d / r; bX = [{ f:.5, k:'tp' }, { f:.5, k:'mkt', t:K3[i3].t + 18e4 }]; break; } i3++; } }
    }
    if (A != null && B != null) break;
    if (k === j + 1440 || k === M.length - 1){ const x = (b.c - e) * d / r;
      if (A == null){ A = x; aX = { t:tb, k:'mkt' }; }
      if (B == null){ B = half ? g1 + 0.5 * x : x; bX = half ? [{ f:.5, k:'tp' }, { f:.5, k:'mkt', t:tb }] : [{ f:1, k:'mkt', t:tb }]; } }
  }
  const bEnd = bX[bX.length - 1].t;
  /* 수수료(R): 진입 + 청산 몫마다 (요율 × 진입가 / 손절 폭). sc = 'm' 지정가 진입·지정가 익절, 't' 전부 시장가 */
  const fx = (k, sc) => sc === 't' ? TAKER : k === 'tp' ? MAKER : TAKER;
  const feeA = sc => ((sc === 't' ? TAKER : MAKER) + fx(aX.k, sc)) * e / r;
  const feeB = sc => ((sc === 't' ? TAKER : MAKER) + bX.reduce((x, q) => x + q.f * fx(q.k, sc), 0)) * e / r;
  /* 펀딩비(R): 들고 있는 동안 지난 정산마다 요율 × 방향(양수면 롱이 냄) × 남은 크기 */
  const fund = (end, hT) => FUND.reduce((x, f) => f.t > t0 && f.t <= end ? x + f.r * d * (hT && f.t > hT ? 0.5 : 1) * e / r : x, 0);
  return { A, B, exitT:Math.max(aX.t, bEnd), stopPct:100 * r / e, fAm:feeA('m'), fAt:feeA('t'), fBm:feeB('m'), fBt:feeB('t'), fuA:fund(aX.t, 0), fuB:fund(bEnd, half ? halfT : 0) };
}
const stat = (TR, f) => { const v = TR.map(f), n = v.length; if (!n) return '—'; const m = v.reduce((x, y) => x + y, 0) / n; return (m >= 0 ? '+' : '') + m.toFixed(2) + 'R'; };
(async () => {
  const end = Math.floor(realNow() / 6e4) * 6e4, start = end - DAYS * 864e5;
  const D = {};
  for (const iv of ['4h', '1h', '5m', '3m', '1m']) D[iv] = await klines(iv, start - 310 * MS[iv], end);
  FUND = await fundingHist(start - 864e5, end + 864e5);
  console.log('source', HOST, Object.entries(D).map(([k, v]) => k + ':' + v.length).join(' '), 'funding:' + FUND.length, 'maker', MAKER, 'taker', TAKER);
  { const g = []; for (let i = 1; i < D['1m'].length; i++) if (D['1m'][i].t - D['1m'][i - 1].t !== 6e4) g.push(D['1m'][i].t); console.log('1m gaps', g.length); }
  M = D['1m']; K3 = D['3m']; KJ3 = K3.map((_, i) => { if (i < 25) return NaN; let h = -Infinity, l = Infinity; for (let q = i - 25; q <= i; q++){ if (K3[q].h > h) h = K3[q].h; if (K3[q].l < l) l = K3[q].l; } return (h + l) / 2; });
  const CMP = [];
  for (const [vn, vo] of VAR){
  const __I = mkI(vo), TR = [], busyTo = { t:0 }, idx = {}; for (const iv of ['4h', '1h', '5m', '3m']) idx[iv] = 0;
  const KD = [0, 0, 0, 0, 0, 0], ZD = {}, RD = {}, SG = [0, 0];
  const days = {}, ep = { cand:null, hot:null }, list = [];
  const i0 = M.findIndex(k => k.t >= start); if (i0 < 0) throw new Error('no 1m data');
  for (let j = i0; j < M.length; j++){
    const T = M[j].t + 6e4; simNow = T + 1000; lastPrice = M[j].c; globalThis.__lp = lastPrice;
    const data = { '1m':M.slice(Math.max(0, j - 299), j + 1).map(k => ({ ...k })) };
    for (const iv of ['4h', '1h', '5m', '3m']){
      const A = D[iv]; while (idx[iv] < A.length && A[idx[iv]].t + MS[iv] <= T) idx[iv]++;   /* idx = 첫 미마감 봉 */
      const closed = A.slice(Math.max(0, idx[iv] - 299), idx[iv]).map(k => ({ ...k }));
      const ot = Math.floor(T / MS[iv]) * MS[iv];
      if (ot < T){ let lo = j; while (lo > 0 && M[lo - 1].t >= ot) lo--; const seg = M.slice(lo, j + 1); closed.push({ t:ot, o:seg[0].o, h:Math.max(...seg.map(x => x.h)), l:Math.min(...seg.map(x => x.l)), c:M[j].c }); }
      data[iv] = closed.slice(-300);
    }
    __I.setData(data);
    const o = __I.calc(); if (!o) continue;
    const [lv] = __I.verdict(o);
    if (o.dir){ KD[o.k]++; ZD[o.z1] = (ZD[o.z1] || 0) + 1; RD[o.r5] = (RD[o.r5] || 0) + 1; SG[o.s3.sig3 ? 1 : 0]++; }
    const day = new RealDate(T + 9 * 36e5).toISOString().slice(0, 10);   /* 한국 날짜 */
    const dd = days[day] || (days[day] = { min:0, dirMin:0, cand:0, candL:0, candS:0, clean:0, hot:0 }); dd.min++; if (o.dir) dd.dirMin++;
    const isC = lv === 4, isH = !!(o.dir && o.k >= 4);
    if (isC && !ep.cand && T >= busyTo.t){ const tr = trade(o, j); if (tr){ TR.push(tr); busyTo.t = tr.exitT; } }
    if (isC && !ep.cand){ dd.cand++; o.dir > 0 ? dd.candL++ : dd.candS++; if (!o.warn.length) dd.clean++; list.push([new RealDate(T + 9 * 36e5).toISOString().slice(0, 16).replace('T', ' '), o.dir > 0 ? 'L' : 'S', o.warn.length ? o.warn.map(w => w.split(':')[0]).join('/') : '-']); }
    if (isH && !ep.hot) dd.hot++;
    ep.cand = isC; ep.hot = isH;
  }
  const K = Object.keys(days).sort().filter(d => days[d].min >= 1400);
  const st = f => { const v = K.map(d => days[d][f]).sort((x, y) => x - y), n = v.length; return { mean:(v.reduce((x, y) => x + y, 0) / n).toFixed(2), med:v[n >> 1], min:v[0], max:v[n - 1], zero:v.filter(x => !x).length }; };
  const rows = [['진입 후보(1분까지)', 'cand'], ['그중 경고 없는 것', 'clean'], ['칩 노란 테두리(3분 신호까지)', 'hot']];
  const L = [`데이터: OKX BTC-USDT-SWAP 무기한 선물, 한국 날짜 ${K[0]}~${K[K.length - 1]} (${K.length}일), 1분마다 판정`, '', '| 항목 | 하루 평균 | 중간값 | 최소 | 최대 | 0번인 날 |', '|---|---|---|---|---|---|'];
  for (const [nm, f] of rows){ const q = st(f); L.push(`| ${nm} | ${q.mean} | ${q.med} | ${q.min} | ${q.max} | ${q.zero} |`); }
  const tot = f => K.reduce((x, d) => x + days[d][f], 0);
  L.push('', `롱 ${tot('candL')} · 숏 ${tot('candS')} (진입 후보 합계 ${tot('cand')})`);
  L.push(`4시간 방향이 정해져 있던 시간 비율 ${(100 * tot('dirMin') / tot('min')).toFixed(1)}% · 하루 종일 관망이던 날 ${K.filter(d => !days[d].dirMin).length}일`);
  const dm = KD.reduce((x, y) => x + y, 0) || 1, pc = v => (100 * v / dm).toFixed(1) + '%';
  L.push('', `방향이 정해져 있던 시간 중 몇 단계까지 맞았나: ${KD.map((v, i) => i + '단계 ' + pc(v)).join(' · ')}`);
  L.push(`1시간 구간: ${Object.entries(ZD).map(([k, v]) => k + ' ' + pc(v)).join(' · ')} / 5분: ${Object.entries(RD).map(([k, v]) => k + ' ' + pc(v)).join(' · ')} / 3분 신호 켜짐 ${pc(SG[1])}`);
  L.push('', '| 날짜(한국) | 진입 후보 | 롱 | 숏 | 경고 없음 | 노란 테두리 | 방향 있던 시간 |', '|---|---|---|---|---|---|---|');
  for (const d of K){ const q = days[d]; L.push(`| ${d} | ${q.cand} | ${q.candL} | ${q.candS} | ${q.clean} | ${q.hot} | ${(100 * q.dirMin / q.min).toFixed(0)}% |`); }
  L.push('', '최근 진입 후보 40개 (한국 시각, 방향, 경고)'); for (const r of list.slice(-40)) L.push('- ' + r.join(' · '));
  const out = L.join('\n'); console.log('\n### ' + vn + '\n' + out);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## ' + vn + '\n\n' + out + '\n\n');
  const qc = st('cand'), qh = st('hot');
  const wr = f => TR.length ? Math.round(100 * TR.filter(t => f(t) > 0).length / TR.length) + '%' : '—';
  const sum = f => { const v = TR.reduce((x, t) => x + f(t), 0); return (v >= 0 ? '+' : '') + v.toFixed(1) + 'R'; };
  const sp = TR.map(t => t.stopPct).sort((x, y) => x - y), spM = sp.length ? sp[sp.length >> 1].toFixed(2) + '%' : '—';
  const nAm = t => t.A - t.fAm - t.fuA, nAt = t => t.A - t.fAt - t.fuA, nBm = t => t.B - t.fBm - t.fuB, nBt = t => t.B - t.fBt - t.fuB;
  CMP.push(`| ${vn} | ${qc.mean} | ${K.length - qc.zero}/${K.length} | ${TR.length} | ${spM} | ${wr(t => t.A)} · ${stat(TR, t => t.A)} | ${wr(nAm)} · ${stat(TR, nAm)} · ${sum(nAm)} | ${stat(TR, nAt)} | ${stat(TR, t => t.B)} | ${wr(nBm)} · ${stat(TR, nBm)} · ${sum(nBm)} | ${stat(TR, nBt)} | ${stat(TR, t => t.fAm)} | ${stat(TR, t => t.fuA)} |`);
  console.log('trades', vn, JSON.stringify(TR.map(t => [+t.A.toFixed(2), +t.B.toFixed(2), +t.fAm.toFixed(2), +t.fuA.toFixed(3), +t.stopPct.toFixed(3)])));
  }
  const cmp = [`수수료 메이커 ${(MAKER * 100).toFixed(3)}% · 테이커 ${(TAKER * 100).toFixed(3)}%, 펀딩비 OKX 실제 기록. 순 = 수수료·펀딩비 뺀 값(승률 · 평균 · 합계). 지정가 = 지정가 진입·지정가 익절·손절은 시장가, 시장가 = 전부 시장가`, '', '| 조건 | 하루 평균 | 나온 날 | 거래 수 | 손절 폭 중간값 | 1.5R 총(승률·평균) | 1.5R 순 지정가 | 1.5R 순 시장가 | 계획 총 | 계획 순 지정가 | 계획 순 시장가 | 1.5R 수수료 평균(지정가) | 1.5R 펀딩 평균 |', '|---|---|---|---|---|---|---|---|---|---|---|---|---|', ...CMP].join('\n');
  console.log('\n### 비교\n' + cmp);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## 비교\n\n' + cmp + '\n');
})();
