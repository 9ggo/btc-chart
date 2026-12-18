// 일목 대시보드 신호 빈도 세기(수동): index.html의 일목 대시보드 계산(calc·verdict)을 그대로 뽑아
// 지난 DAYS일 동안 1분마다 다시 돌려서, 하루에 '진입 후보'(1분 타이밍까지 다 맞음)와 '칩 노란 테두리'(3분 신호까지 맞음)가 몇 번 나오는지 셈
// 실행: GitHub Actions 'Ichimoku dashboard backtest'(이 파일을 바꿔 푸시하면 돎). 결과는 실행 화면 요약과 로그
// 봉: 바이낸스 선물(fapi)을 먼저 시도하고 막히면 바이낸스 현물(data-api.binance.vision). 마감된 상위 봉은 실제 봉, 진행 중인 봉은 그때까지의 1분봉으로 만듦(미래 값 안 씀)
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
let SRC = '';
async function klines(iv, from, to){
  const out = []; let st = from;
  const urls = [`https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=${iv}&limit=1500`, `https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=${iv}&limit=1000`];
  while (st < to){
    let j = null;
    for (const u of (SRC ? [SRC === 'fut' ? urls[0] : urls[1]] : urls)){
      try { const r = await fetch(`${u}&startTime=${st}&endTime=${to}`); if (r.ok){ j = await r.json(); if (!SRC) SRC = u.includes('fapi') ? 'fut' : 'spot'; break; } } catch (e){}
    }
    if (!Array.isArray(j) || !j.length) break;
    for (const k of j) out.push({ t:k[0], o:+k[1], h:+k[2], l:+k[3], c:+k[4] });
    st = j[j.length - 1][0] + MS[iv];
  }
  return out;
}
/* 거래 흉내: 진입 = 신호 난 1분봉 종가, 손절 = 대시보드 ★ 손절(없으면 건너뜀). 같은 봉에서 손절·목표가 다 닿으면 손절로 침(보수적). 최대 24시간
   A = 고정 1.5R 목표, B = 대시보드 계획(1차 목표에서 절반, 남은 건 본전 손절 + 3분봉이 3분 기준선 반대로 마감하면 청산) */
let M = null, K3 = null, KJ3 = null;
function trade(o, j){
  if (!o.pick || !o.tp1) return null;
  const d = o.dir, e = o.p, st = o.pick.v, r = Math.abs(e - st), tA = e + 1.5 * r * d, tp1 = o.tp1.v, fee = e * 0.001 / r;
  let A = null, B = null, half = false, bStop = st, i3 = 0, exitT = 0;
  while (i3 < K3.length && K3[i3].t + 18e4 <= M[j].t + 6e4) i3++;
  for (let k = j + 1; k < M.length && k <= j + 1440; k++){
    const b = M[k], lo = d > 0 ? b.l : -b.h, hi = d > 0 ? b.h : -b.l, S = d > 0 ? st : -st;
    if (!A){ if (lo <= S) A = -1; else if (hi >= (d > 0 ? tA : -tA)) A = 1.5; }
    if (!B){
      const bs = d > 0 ? bStop : -bStop;
      if (lo <= bs) B = half ? 0.5 * Math.abs(tp1 - e) / r : -1;
      else if (!half && hi >= (d > 0 ? tp1 : -tp1)){ half = true; bStop = e; }
      if (!B && half){ while (i3 < K3.length && K3[i3].t + 18e4 <= b.t + 6e4){ if ((K3[i3].c - KJ3[i3]) * d < 0){ B = 0.5 * Math.abs(tp1 - e) / r + 0.5 * (K3[i3].c - e) * d / r; break; } i3++; } }
    }
    if (A != null && B != null){ exitT = b.t + 6e4; break; }
    if (k === j + 1440 || k === M.length - 1){ const x = (b.c - e) * d / r; if (A == null) A = x; if (B == null) B = half ? 0.5 * Math.abs(tp1 - e) / r + 0.5 * x : x; exitT = b.t + 6e4; }
  }
  return { A, B, fee, exitT };
}
const stat = (TR, f) => { const v = TR.map(f), n = v.length; if (!n) return '—'; const m = v.reduce((x, y) => x + y, 0) / n; return (m >= 0 ? '+' : '') + m.toFixed(2) + 'R'; };
(async () => {
  const end = Math.floor(realNow() / 6e4) * 6e4, start = end - DAYS * 864e5;
  const D = {};
  for (const iv of ['4h', '1h', '5m', '3m', '1m']) D[iv] = await klines(iv, start - 310 * MS[iv], end);
  console.log('source', SRC, Object.entries(D).map(([k, v]) => k + ':' + v.length).join(' '));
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
  const L = [`데이터: 바이낸스 ${SRC === 'fut' ? '선물' : '현물'} BTCUSDT, 한국 날짜 ${K[0]}~${K[K.length - 1]} (${K.length}일), 1분마다 판정`, '', '| 항목 | 하루 평균 | 중간값 | 최소 | 최대 | 0번인 날 |', '|---|---|---|---|---|---|'];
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
  const win = TR.length ? Math.round(100 * TR.filter(t => t.A > 0).length / TR.length) + '%' : '—';
  CMP.push(`| ${vn} | ${tot('cand')} | ${qc.mean} | ${K.length - qc.zero}/${K.length} | ${tot('candL')}/${tot('candS')} | ${TR.length} | ${win} | ${stat(TR, t => t.A)} | ${stat(TR, t => t.A - t.fee)} | ${stat(TR, t => t.B)} | ${stat(TR, t => t.B - t.fee)} |`);
  console.log('trades', vn, JSON.stringify(TR.map(t => [+t.A.toFixed(2), +t.B.toFixed(2), +t.fee.toFixed(2)])));
  }
  const cmp = ['| 조건 | 진입 후보 | 하루 평균 | 나온 날 | 롱/숏 | 거래 수 | 1.5R 승률 | 1.5R 평균 | 1.5R 수수료 0.1% 뒤 | 계획대로 평균 | 계획대로 수수료 뒤 |', '|---|---|---|---|---|---|---|---|---|---|---|', ...CMP].join('\n');
  console.log('\n### 비교\n' + cmp);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## 비교\n\n' + cmp + '\n');
})();
