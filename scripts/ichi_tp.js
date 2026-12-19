// 일목 대시보드 익절 거리 비교(수동): v1.5.0 조합(구간 1.5·4시간 ±2·15분 6봉·5분 20/3분 30·1시간 구름 손절 ≥0.15%·지정가 진입)을 그대로 두고
// 익절만 2R~10R·본전 이동·추적 청산으로 바꿔 OKX BTC-USDT-SWAP 1분봉(기본 180일)·VIP2 수수료·펀딩비로 비교. 앞 2/3 = 학습, 뒤 1/3 = 검증
// 실행: GitHub Actions 'Ichimoku take-profit compare' (이 파일을 바꿔 푸시하면 돎). 결과는 실행 로그·요약. 한 거래 최대 보유 CAP_D일(기본 3일), 넘으면 종가 청산
const fs = require('fs');
const DAYS = +(process.env.DAYS || 180), MODE = process.argv[2] || 'sig';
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
const BASE = { near:1.5, sc:2, w3:20, w1:30, w5:6, smin:0, rr:3, gate:false };   /* v1.5.0 대시보드 조합, gate:false = 신호를 모두 기록(손절 폭 0.15% 미만은 아래에서 뺌) */   /* gate:false = 손절 폭과 상관없이 신호를 모두 기록(손절은 pick에서 고름) */
const PATCH = [['rule', /const RULE = \{[^}]*\}/, P => 'const RULE = ' + JSON.stringify(P)]];   /* index.html 일목 대시보드의 판정 규칙 한 줄을 바꿈 */
const mkI = (o) => {
  const P = { ...BASE, ...o }; let code = blk;
  { const an = '    const R1 = pick ? p + pick.dist * RULE.rr * d : null'; if (code.split(an).length !== 2) throw new Error('anchor sw'); code = code.replace(an, '    out.sw = sw;\n' + an); }
  for (const [k, a, f] of PATCH){ if ((code.match(new RegExp(a.source, 'g')) || []).length !== 1) throw new Error('anchor ' + k); code = code.replace(a, f(P)); }
  new Function(...Object.keys(env), `let lastPrice; Object.defineProperty(globalThis, '__lp', { set(v){ lastPrice = v; }, configurable:true }); ${code}`)(...Object.values(env));
  return globalThis.__I;
};
const MS = { '1m':6e4, '3m':18e4, '5m':3e5, '15m':9e5, '1h':36e5, '4h':144e5 };
const TF = ['4h', '1h', '15m', '5m', '3m'];   /* v1.5.0 대시보드 시간대(1분봉 M으로 진행 중인 봉을 만듦) */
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
const OKBAR = { '1m':'1m', '3m':'3m', '5m':'5m', '15m':'15m', '1h':'1H', '4h':'4H' };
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


const CAP = Math.round(+(process.env.CAP_D || 3) * 1440);
/* 익절 방식: t = 고정 목표 R, be = 이만큼 가면 손절을 진입가로, tr = 이만큼 가면 추적 시작(최고점 − tw R) */
const VAR = [
  ...[2, 3, 4, 5, 6, 8, 10].map(t => ({ k:`${t}R 지정가`, t })),
  { k:'6R, 3R 닿으면 손절 본전', t:6, be:3 },
  { k:'10R, 3R 닿으면 손절 본전', t:10, be:3 },
  { k:'추적: 2R 닿으면 최고점 −1.5R', t:Infinity, tr:2, tw:1.5 },
  { k:'추적: 3R 닿으면 최고점 −2R', t:Infinity, tr:3, tw:2 },
  { k:'추적: 4R 닿으면 최고점 −2R, 목표 10R', t:10, tr:4, tw:2 },
];
async function run(){
  const end = Math.floor(realNow() / 6e4) * 6e4, start = end - DAYS * 864e5;
  const D = {};
  for (const iv of ['4h', '1h', '15m', '5m', '3m', '1m']) D[iv] = await klines(iv, start - 310 * MS[iv], end);
  const FUND = await fundingHist(start - 864e5, end + 864e5);
  console.log('source', HOST, Object.entries(D).map(([k, v]) => k + ':' + v.length).join(' '), 'funding:' + FUND.length);
  const fAvg = FUND.length ? FUND.reduce((x, f) => x + f.r, 0) / FUND.length : 0, f0 = FUND.length ? FUND[0].t : Infinity;
  const fundAt = (a, b) => { let s = 0; for (let t = Math.ceil(a / 288e5) * 288e5; t <= b && t < f0; t += 288e5) s += fAvg; for (const f of FUND) if (f.t > a && f.t <= b) s += f.r; return s; };
  const M = D['1m'], i0 = M.findIndex(k => k.t >= start);
  const I = mkI({}), idx = {}; for (const iv of TF) idx[iv] = 0;
  const SG = []; let prev = false;
  for (let j = i0; j < M.length; j++){
    const T = M[j].t + 6e4; simNow = T + 1000; globalThis.__lp = M[j].c;
    const data = {};
    for (const iv of TF){
      const A = D[iv]; while (idx[iv] < A.length && A[idx[iv]].t + MS[iv] <= T) idx[iv]++;
      const closed = A.slice(Math.max(0, idx[iv] - 299), idx[iv]).map(k => ({ ...k }));
      const ot = Math.floor(T / MS[iv]) * MS[iv];
      if (ot < T){ let lo = j; while (lo > 0 && M[lo - 1].t >= ot) lo--; const seg = M.slice(lo, j + 1); closed.push({ t:ot, o:seg[0].o, h:Math.max(...seg.map(x => x.h)), l:Math.min(...seg.map(x => x.l)), c:M[j].c }); }
      data[iv] = closed.slice(-300);
    }
    I.setData(data);
    const o = I.calc(); if (!o){ prev = false; continue; }
    const isC = I.verdict(o)[0] === 4;
    if (isC && !prev){ const h = o.stops.find(x => x.h1); if (h && h.pct >= 0.15) SG.push({ j, t:T, d:o.dir, e:o.p, S:h.v }); }
    prev = isC;
  }
  console.log('signals with 1H cloud stop >= 0.15%:', SG.length);
  /* 한 신호를 한 방식으로: 지정가(다음 5분 안에 신호 가격을 뚫고 지나간 봉이 있어야 체결). 같은 봉에서 손절·목표 둘 다면 손절. 손절 이동은 다음 봉부터 */
  function walk(s, v){
    const { j, d, e, S } = s, r = Math.abs(e - S); let f = -1;
    for (let k = j + 1; k <= j + 5 && k < M.length; k++) if (d > 0 ? M[k].l < e : M[k].h > e){ f = k; break; }
    if (f < 0) return null;
    const t0 = M[f].t; let stop = -1, peak = 0, out = null;
    for (let k = f; k < M.length; k++){
      const b = M[k], tb = b.t + 6e4, fl = ((d > 0 ? b.l : b.h) - e) * d / r, fh = k === f ? 0 : ((d > 0 ? b.h : b.l) - e) * d / r;
      if (fl <= stop){ out = [stop, tb, stop <= -1 ? 'sl' : 'ts']; break; }
      if (fh >= v.t){ out = [v.t, tb, 'tp']; break; }
      if (k - j >= CAP || k === M.length - 1){ if (k === M.length - 1 && k - j < CAP) return null; out = [(b.c - e) * d / r, tb, 'cap']; break; }
      if (fh > peak) peak = fh;
      if (v.be && peak >= v.be) stop = Math.max(stop, 0);
      if (v.tr && peak >= v.tr) stop = Math.max(stop, peak - v.tw);
    }
    const [g, te, kd] = out, er = e / r;
    const n = g - (MAKER + (kd === 'tp' ? MAKER : TAKER)) * er - fundAt(t0, te) * d * er;
    return { t:s.t, t0, te, g, n, kd };
  }
  const cut = start + (end - start) * 2 / 3, days = (a, b) => (b - a) / 864e5;
  const fm = x => (x >= 0 ? '+' : '') + x.toFixed(2);
  const st = v => { const n = v.length; if (!n) return null; let s = 0, pk = 0, dd = 0, run = 0, mr = 0;
    for (const x of v){ s += x.n; pk = Math.max(pk, s); dd = Math.max(dd, pk - s); run = x.n < 0 ? run + 1 : 0; mr = Math.max(mr, run); }
    const m = s / n, sd = Math.sqrt(v.reduce((a, x) => a + (x.n - m) ** 2, 0) / Math.max(1, n - 1));
    return { n, w:v.filter(x => x.n > 0).length / n, m, se:sd / Math.sqrt(n), s, dd, mr, hold:v.reduce((a, x) => a + (x.te - x.t0), 0) / n / 36e5, cap:v.filter(x => x.kd === 'cap').length / n }; };
  const cell = (z, dn) => z ? `${z.n}건(하루 ${(z.n / dn).toFixed(2)}) · 승률 ${Math.round(z.w * 100)}% · ${fm(z.m)}R ±${z.se.toFixed(2)} · 합 ${fm(z.s)}R · 최대 연속 손실 ${z.mr} · 최대 낙폭 ${z.dd.toFixed(1)}R · 평균 보유 ${z.hold.toFixed(1)}시간${z.cap ? ` · 시간 초과 ${Math.round(z.cap * 100)}%` : ''}` : '—';
  const L = [`데이터: OKX ${HOST} BTC-USDT-SWAP 1분봉 ${new Date(start + 9 * 36e5).toISOString().slice(0, 10)}~${new Date(end + 9 * 36e5).toISOString().slice(0, 10)} (한국 날짜), 학습 ~${new Date(cut + 9 * 36e5).toISOString().slice(0, 10)} / 검증 그 뒤`,
    `조합: v1.5.0 대시보드(구간 1.5·4시간 ±2·15분 6봉·5분 20/3분 30·1시간 구름 손절 ≥0.15%·지정가 진입·경고 포함). 수수료 메이커 ${(MAKER * 100).toFixed(3)}%·테이커 ${(TAKER * 100).toFixed(3)}%, 펀딩비 포함. 최대 보유 ${CAP / 1440}일. 거래가 열려 있는 동안 새 신호는 건너뜀`,
    `신호 ${SG.length}개`, '', '| 익절 방식 | 학습(앞 2/3) | 검증(뒤 1/3) | 전체 |', '|---|---|---|---|'];
  for (const v of VAR){
    const tr = []; let busy = 0;
    for (const s of SG){ if (s.t < busy) continue; const w = walk(s, v); if (!w) continue; busy = w.te; tr.push(w); }
    const A = tr.filter(x => x.t < cut), B = tr.filter(x => x.t >= cut);
    L.push(`| ${v.k} | ${cell(st(A), days(start, cut))} | ${cell(st(B), days(cut, end))} | ${cell(st(tr), days(start, end))} |`);
  }
  const outS = L.join('\n'); console.log(outS);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, outS + '\n');
}
run().catch(e => { console.error(e); process.exit(1); });
