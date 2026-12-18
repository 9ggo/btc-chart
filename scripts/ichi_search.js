// 일목 대시보드 조합 찾기(수동): OKX BTC-USDT-SWAP 무기한 선물 1분봉으로 진입 조건 × 손절 × 익절 × 체결 방식을 넓게 돌려서
// 수수료(VIP2)·펀딩비 뺀 평균 R이 양수인 조합을 찾음. 과최적화를 막으려고 앞 2/3 기간(학습)에서 고르고 뒤 1/3(검증)에서 확인
// 실행: GitHub Actions 'Ichimoku combo search' (이 파일을 바꿔 푸시하면 돎). 1단계 sig(진입 조건 묶음별 병렬) → 2단계 pick(합쳐서 고르기)
// PC에서(Node 18 이상, 저장소 폴더): `NEAR=1.0 node scripts/ichi_search.js sig` 를 NEAR 0.3·0.6·1.0·1.5로 돌린 뒤 `node scripts/ichi_search.js pick` (SC=2나 3을 주면 4시간 문턱 하나만)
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
const BASE = { near:0.3, cost:0.0, sc:3, w3:10, w1:15, w5:6 };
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
  { const an = '    const R1 = pick ? p + pick.dist * 1.5 * d : null'; if (code.split(an).length !== 2) throw new Error('anchor sw'); code = code.replace(an, '    out.sw = sw;\n' + an); }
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

/* ---------- 1단계: 신호와 결과 ---------- */
const TG = [1, 1.5, 2, 3];                      // 고정 익절 R
const STOPK = ['1분 구조', '3분 기준선', '3분 구름', '1시간 구름'], STOPN = ['S1', 'K3', 'C3', 'H1'];
async function sig(){
  const near = +(process.env.NEAR || 1.0);
  const end = Math.floor(realNow() / 6e4) * 6e4, start = end - DAYS * 864e5;
  const D = {};
  for (const iv of ['4h', '1h', '5m', '3m', '1m']) D[iv] = await klines(iv, start - 310 * MS[iv], end);
  const FUND = await fundingHist(start - 864e5, end + 864e5);
  console.log('source', HOST, Object.entries(D).map(([k, v]) => k + ':' + v.length + ' from ' + new Date(v[0].t).toISOString()).join(' '), 'funding:' + FUND.length + (FUND.length ? ' from ' + new Date(FUND[0].t).toISOString() : ''));
  const fAvg = FUND.length ? FUND.reduce((x, f) => x + f.r, 0) / FUND.length : 0, f0 = FUND.length ? FUND[0].t : Infinity;
  /* 펀딩 기록이 없는 앞쪽 기간은 평균 요율로 8시간마다(00·08·16 UTC) 친다 */
  const fundAt = (a, b) => { let s = 0; for (let t = Math.ceil(a / 288e5) * 288e5; t <= b && t < f0; t += 288e5) s += fAvg; for (const f of FUND) if (f.t > a && f.t <= b) s += f.r; return s; };
  const M = D['1m'], K3 = D['3m'], KJ3 = K3.map((_, i) => { if (i < 25) return NaN; let h = -Infinity, l = Infinity; for (let q = i - 25; q <= i; q++){ if (K3[q].h > h) h = K3[q].h; if (K3[q].l < l) l = K3[q].l; } return (h + l) / 2; });
  const i0 = M.findIndex(k => k.t >= start);
  /* 한 신호·한 손절·한 체결에서 결과: 고정 R 목표 4개 + 계획(1차 목표 절반, 나머지 본전 손절·3분 기준선 마감 청산). 같은 봉에서 손절·목표 둘 다면 손절(보수적) */
  function walk(j, d, e, S, tp1R, fill){
    const r = Math.abs(e - S); let s = j + 1, t0 = M[j].t + 6e4, fillBar = -1;
    if (fill === 'lim'){ fillBar = -1; for (let k = j + 1; k <= j + 5 && k < M.length; k++){ if ((d > 0 ? M[k].l < e : M[k].h > e)){ fillBar = k; break; } } if (fillBar < 0) return null; s = fillBar; t0 = M[fillBar].t; }
    const res = {}; let left = TG.length;
    let P = null, half = false, halfT = 0, i3 = 0; while (i3 < K3.length && K3[i3].t + 18e4 <= t0) i3++;
    for (let k = s; k < M.length && k <= j + 1440; k++){
      const b = M[k], tb = b.t + 6e4, fl = ((d > 0 ? b.l : b.h) - e) * d / r, fh = k === fillBar ? -Infinity : ((d > 0 ? b.h : b.l) - e) * d / r;
      for (const T of TG) if (!res[T]){ if (fl <= -1) { res[T] = [-1, tb, 'sl']; left--; } else if (fh >= T){ res[T] = [T, tb, 'tp']; left--; } }
      if (!P){
        if (fl <= (half ? 0 : -1)) P = half ? [tp1R / 2, tb, 'sl', halfT] : [-1, tb, 'sl', 0];
        else if (!half && fh >= tp1R){ half = true; halfT = tb; }
        if (!P && half){ while (i3 < K3.length && K3[i3].t + 18e4 <= tb){ if ((K3[i3].c - KJ3[i3]) * d < 0){ P = [tp1R / 2 + 0.5 * (K3[i3].c - e) * d / r, K3[i3].t + 18e4, 'mkt', halfT]; break; } i3++; } }
      }
      if (!left && P) break;
      if (k === j + 1440 || k === M.length - 1){ const x = (b.c - e) * d / r; for (const T of TG) if (!res[T]) res[T] = [x, tb, 'mkt']; if (!P) P = half ? [tp1R / 2 + 0.5 * x, tb, 'mkt', halfT] : [x, tb, 'mkt', 0]; break; }
    }
    if (!P || TG.some(T => !res[T])) return null;
    const er = e / r, fin = fill === 'lim' ? MAKER : TAKER, fx = k => k === 'tp' ? MAKER : TAKER;
    const o = { t0, er };
    for (const T of TG){ const [g, te, kd] = res[T]; o['R' + T] = [+g.toFixed(4), +(g - (fin + fx(kd)) * er - fundAt(t0, te) * d * er).toFixed(4), te]; }
    { const [g, te, kd, hT] = P; const fee = hT ? (fin + 0.5 * MAKER + 0.5 * fx(kd)) * er : (fin + fx(kd)) * er;
      const fu = hT ? (fundAt(t0, hT) + 0.5 * fundAt(hT, te)) * d * er : fundAt(t0, te) * d * er;
      o.P = [+g.toFixed(4), +(g - fee - fu).toFixed(4), te]; }
    return o;
  }
  const out = { near, days:DAYS, start, end, src:HOST, maker:MAKER, taker:TAKER, combos:[] };
  for (const sc of (process.env.SC ? [+process.env.SC] : [2, 3])) for (const w5 of [6, 12]) for (const [w3, w1] of [[10, 15], [20, 30]]){
    const I = mkI({ near, sc, w5, w3, w1 }), idx = {}; for (const iv of ['4h', '1h', '5m', '3m']) idx[iv] = 0;
    const SG = []; let prev = false;
    for (let j = i0; j < M.length; j++){
      const T = M[j].t + 6e4; simNow = T + 1000; globalThis.__lp = M[j].c;
      const data = { '1m':M.slice(Math.max(0, j - 299), j + 1).map(k => ({ ...k })) };
      for (const iv of ['4h', '1h', '5m', '3m']){
        const A = D[iv]; while (idx[iv] < A.length && A[idx[iv]].t + MS[iv] <= T) idx[iv]++;
        const closed = A.slice(Math.max(0, idx[iv] - 299), idx[iv]).map(k => ({ ...k }));
        const ot = Math.floor(T / MS[iv]) * MS[iv];
        if (ot < T){ let lo = j; while (lo > 0 && M[lo - 1].t >= ot) lo--; const seg = M.slice(lo, j + 1); closed.push({ t:ot, o:seg[0].o, h:Math.max(...seg.map(x => x.h)), l:Math.min(...seg.map(x => x.l)), c:M[j].c }); }
        data[iv] = closed.slice(-300);
      }
      I.setData(data);
      const o = I.calc(); if (!o){ prev = false; continue; }
      const isC = I.verdict(o)[0] === 4;
      if (isC && !prev){
        const d = o.dir, e = o.p, st = {};
        for (const x of o.stops){ const ti = STOPK.findIndex(k => x.nm.startsWith(k)); if (ti < 0) continue;
          const dist = x.dist, sw = o.sw, R1 = 1.5, swR = (sw - e) * d / dist, tp1R = swR > 0.5 ? Math.min(swR, R1) : R1;
          st[STOPN[ti]] = { pct:+x.pct.toFixed(4), m:walk(j, d, e, x.v, tp1R, 'mkt'), l:walk(j, d, e, x.v, tp1R, 'lim') }; }
        const warn = o.warn.filter(w => !w.startsWith('비용 미달')).length;
        SG.push({ t:T, day:new RealDate(T + 9 * 36e5).toISOString().slice(0, 10), d, warn, strong:!!o.s3.strong, st });
      }
      prev = isC;
    }
    out.combos.push({ near, sc, w5, w3, w1, sig:SG });
    console.log(`near ${near} sc ${sc} w5 ${w5} w3 ${w3} w1 ${w1}: ${SG.length} signals`);
  }
  fs.mkdirSync('out', { recursive:true }); fs.writeFileSync(`out/sig-${near}-${process.env.SC || 'all'}.json`, JSON.stringify(out));
}
/* ---------- 2단계: 고르기 ---------- */
function pick(){
  const files = fs.readdirSync('out', { recursive:true }).filter(f => /sig-.*\.json$/.test(f)).map(f => JSON.parse(fs.readFileSync('out/' + f, 'utf8')));
  if (!files.length) throw new Error('no sig files');
  const { start, end, maker, taker, src } = files[0], cut = start + (end - start) * 2 / 3;
  const dayN = (a, b) => (b - a) / 864e5;
  const CF = [];
  for (const f of files) for (const c of f.combos) for (const stop of ['auto', 'S1', 'K3', 'C3', 'H1']) for (const mn of [0.15, 0.25, 0.4]) for (const tg of ['R1', 'R1.5', 'R2', 'R3', 'P']) for (const fill of ['m', 'l']) for (const wf of ['all', 'clean']){
    const tr = { a:[], b:[] }; let busy = 0;
    for (const s of c.sig){
      if (wf === 'clean' && s.warn) continue;
      let x = null;
      if (stop === 'auto'){ for (const k of ['S1', 'K3', 'C3']) if (s.st[k] && s.st[k].pct >= mn){ x = s.st[k]; break; } }
      else if (s.st[stop] && s.st[stop].pct >= mn) x = s.st[stop];
      if (!x) continue; const w = x[fill]; if (!w) continue;
      if (w.t0 < busy) continue;
      const [g, n, te] = w[tg]; busy = te;
      (s.t < cut ? tr.a : tr.b).push({ g, n, d:s.d, t:s.t });
    }
    CF.push({ key:`구간 ${c.near} · 4시간 ±${c.sc} · 5분 ${c.w5}봉 · 3분 ${c.w3}/1분 ${c.w1} · 손절 ${stop} ≥${mn}% · 익절 ${tg === 'P' ? '계획' : tg.slice(1) + 'R'} · ${fill === 'm' ? '시장가 진입' : '지정가 진입'} · ${wf === 'clean' ? '경고 없는 것만' : '경고 포함'}`, a:tr.a, b:tr.b });
  }
  const S = v => { const n = v.length; if (!n) return { n:0 }; const m = v.reduce((x, y) => x + y.n, 0) / n, g = v.reduce((x, y) => x + y.g, 0) / n, w = v.filter(y => y.n > 0).length / n, sd = Math.sqrt(v.reduce((x, y) => x + (y.n - m) ** 2, 0) / Math.max(1, n - 1)); return { n, m, g, w, sum:m * n, se:sd / Math.sqrt(n) }; };
  const fm = x => (x >= 0 ? '+' : '') + x.toFixed(2);
  const row = c => { const A = S(c.a), B = S(c.b); return `| ${c.key} | ${(A.n / dayN(start, cut)).toFixed(2)} | ${A.n} · ${Math.round(A.w * 100)}% · ${fm(A.m)}R (총 ${fm(A.g)}) · 합 ${fm(A.sum)}R | ${B.n ? `${B.n} · ${Math.round(B.w * 100)}% · ${fm(B.m)}R ±${B.se.toFixed(2)} (총 ${fm(B.g)}) · 합 ${fm(B.sum)}R` : '—'} |`; };
  for (const c of CF){ c.A = S(c.a); c.B = S(c.b); }
  const ok = CF.filter(c => c.A.n >= 30);
  ok.sort((x, y) => y.A.m - x.A.m);
  const pos = ok.filter(c => c.A.m > 0), posB = pos.filter(c => c.B.n >= 10), posBB = posB.filter(c => c.B.m > 0);
  const top = ok.slice(0, 15), top50 = ok.slice(0, 50).filter(c => c.B.n >= 5).map(c => c.B.m).sort((x, y) => x - y);
  const L = [`데이터: OKX ${src} BTC-USDT-SWAP 1분봉, ${new Date(start + 9 * 36e5).toISOString().slice(0, 10)}~${new Date(end + 9 * 36e5).toISOString().slice(0, 10)} (한국 날짜). 학습 = 앞 2/3 (~${new Date(cut + 9 * 36e5).toISOString().slice(0, 10)}), 검증 = 뒤 1/3`,
    `수수료 메이커 ${(maker * 100).toFixed(3)}% · 테이커 ${(taker * 100).toFixed(3)}%, 펀딩비 OKX 기록(기록 없는 앞부분은 평균 요율). 순 R = 수수료·펀딩비 뺀 값. 지정가 진입은 다음 5분 안에 신호 가격을 뚫고 지나간 봉이 있어야 체결로 침`,
    `조합 수 ${CF.length}, 학습 거래 30건 이상 ${ok.length}, 그중 학습 순 R 양수 ${pos.length}, 검증 거래 10건 이상 ${posB.length}, 검증도 양수 ${posBB.length} (${posB.length ? Math.round(100 * posBB.length / posB.length) : 0}%)`,
    `학습 상위 50개의 검증 평균 R 중간값 ${top50.length ? fm(top50[top50.length >> 1]) : '—'}R (${top50.length}개)`,
    '', '### 학습 기간 순 R 상위 15', '| 조합 | 학습 하루 거래 | 학습: 건수 · 승률 · 순 평균 · 합 | 검증: 건수 · 승률 · 순 평균 ±표준오차 · 합 |', '|---|---|---|---|', ...top.map(row)];
  /* 검증에서도 버틴 것: 학습·검증 모두 양수이고 둘 다 20건 이상, 두 기간 중 낮은 쪽 평균 R로 줄 세움 */
  const both = ok.filter(c => c.A.m > 0 && c.B.n >= 20 && c.B.m > 0).sort((x, y) => Math.min(y.A.m, y.B.m) - Math.min(x.A.m, x.B.m)).slice(0, 15);
  L.push('', '### 학습·검증 둘 다 양수(검증 20건 이상), 낮은 쪽 기준 상위 15', '| 조합 | 학습 하루 거래 | 학습 | 검증 |', '|---|---|---|---|', ...both.map(row));
  /* 전체 기간 평균 R 순: 학습·검증 둘 다 양수(학습 30·검증 20건 이상) 중 180일 전체 한 건당 순 R이 높은 순 */
  const allM = c => (c.A.sum + c.B.sum) / (c.A.n + c.B.n);
  const best = ok.filter(c => c.A.m > 0 && c.B.n >= 20 && c.B.m > 0).sort((x, y) => allM(y) - allM(x)).slice(0, 15);
  L.push('', '### 둘 다 양수 중 전체 기간 평균 R 상위 15', '| 조합 | 전체: 건수 · 하루 · 평균 R | 학습 | 검증 |', '|---|---|---|---|', ...best.map(c => row(c).replace(/^\| ([^|]+) \| [^|]+ \|/, (m0, k) => `| ${k} | ${c.A.n + c.B.n} · ${((c.A.n + c.B.n) / dayN(start, end)).toFixed(2)} · ${fm(allM(c))}R |`)));
  /* 축별 평균: 조건 하나씩 바꿨을 때 학습·검증 평균 R이 어떻게 움직이나 (요인별 경향) */
  const axis = (nm, re) => { const g = {}; for (const c of ok){ const k = (c.key.match(re) || [])[0]; if (!k) continue; (g[k] = g[k] || []).push(c); } return [`- ${nm}: ` + Object.entries(g).map(([k, v]) => `${k} 학습 ${fm(v.reduce((x, c) => x + c.A.m, 0) / v.length)} / 검증 ${fm(v.filter(c => c.B.n).reduce((x, c) => x + c.B.m, 0) / Math.max(1, v.filter(c => c.B.n).length))}`).join(' · ')]; };
  L.push('', '### 조건별 평균 순 R (학습 / 검증, 학습 30건 이상 조합 평균)', ...axis('익절', /익절 [^ ]+/), ...axis('손절', /손절 [A-Za-z0-9]+ ≥[0-9.]+%/).slice(0, 1), ...axis('진입 체결', /(시장가|지정가) 진입/), ...axis('1시간 구간', /구간 [0-9.]+/), ...axis('4시간 문턱', /4시간 ±[0-9]/), ...axis('경고', /경고[^|]*$/));
  const now = CF.find(c => c.key.startsWith('구간 0.3 · 4시간 ±3 · 5분 6봉 · 3분 10/1분 15 · 손절 auto ≥0.4% · 익절 1.5R · 시장가 진입 · 경고 포함'));
  if (now) L.push('', '### 지금 대시보드 규칙(손절 비용 4배 0.4%, 1.5R, 시장가)', '| 조합 | 학습 하루 거래 | 학습 | 검증 |', '|---|---|---|---|', row(now));
  const outS = L.join('\n'); console.log(outS);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, outS + '\n');
  fs.writeFileSync('out/pick.md', outS);
}
(MODE === 'pick' ? Promise.resolve().then(pick) : sig()).catch(e => { console.error(e); process.exit(1); });
