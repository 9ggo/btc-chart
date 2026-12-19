// 일목 대시보드 익절 거리 비교 — 바이낸스 판(수동): ichi_tp.js와 같은 조합·같은 익절 방식을 바이낸스 BTCUSDT 무기한 선물 1분봉 공개 아카이브
// (data.binance.vision 월별 파일, 2020-01부터)로 돌림. 3분·5분·15분·1시간·4시간봉은 1분봉을 묶어서 만듦. 수수료는 OKX VIP2(원식님 거래소), 펀딩비는 바이낸스 기록
// 실행: GitHub Actions 'Ichimoku take-profit compare (Binance)' (이 파일을 바꿔 푸시하면 돎). 해마다 병렬(sig) → 합치기(sum). 결과는 실행 로그·요약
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

const { execSync } = require('child_process');
const MODE2 = process.argv[2] || 'sig';
const ymAdd = (ym, k) => { let [y, m] = ym.split('-').map(Number); m += k; while (m > 12){ m -= 12; y++; } while (m < 1){ m += 12; y--; } return `${y}-${String(m).padStart(2, '0')}`; };
const ymT = ym => RealDate.UTC(+ym.slice(0, 4), +ym.slice(5, 7) - 1, 1);
async function zipCsv(url){
  for (let tr = 0; tr < 5; tr++){
    try { const r = await fetch(url); if (r.status === 404) return null; if (!r.ok) throw new Error('HTTP ' + r.status);
      fs.writeFileSync('/tmp/z.zip', Buffer.from(await r.arrayBuffer())); return execSync('unzip -p /tmp/z.zip', { maxBuffer:1 << 30 }).toString(); }
    catch (e){ console.log('retry', url, e.message); await new Promise(r => setTimeout(r, 2000 * (tr + 1))); }
  }
  throw new Error('download failed ' + url);
}
const BV = 'https://data.binance.vision/data/futures/um/monthly';
async function load(from, to){   /* from·to = 'YYYY-MM', 둘 다 포함 */
  const M = [], F = []; let miss = [];
  for (let ym = from; ymT(ym) <= ymT(to); ym = ymAdd(ym, 1)){
    const c = await zipCsv(`${BV}/klines/BTCUSDT/1m/BTCUSDT-1m-${ym}.zip`);
    if (!c){ miss.push(ym); continue; }
    for (const ln of c.split('\n')){ const x = ln.split(','); const t = +x[0]; if (!(t > 0)) continue; M.push({ t:t > 1e14 ? Math.floor(t / 1000) : t, o:+x[1], h:+x[2], l:+x[3], c:+x[4] }); }
    const f = await zipCsv(`${BV}/fundingRate/BTCUSDT/BTCUSDT-fundingRate-${ym}.zip`);
    if (f) for (const ln of f.split('\n')){ const x = ln.split(','); const t = +x[0]; if (t > 0) F.push({ t, r:+x[2] }); }
  }
  M.sort((a, b) => a.t - b.t); F.sort((a, b) => a.t - b.t);
  const U = []; for (const k of M) if (!U.length || k.t > U[U.length - 1].t) U.push(k);
  console.log(`1m ${U.length} bars ${new RealDate(U[0].t).toISOString()} ~ ${new RealDate(U[U.length - 1].t).toISOString()}, funding ${F.length}, missing months: ${miss.join(' ') || 'none'}`);
  return { M:U, F };
}
const agg = (M, ms) => { const o = []; let cur = null;
  for (const k of M){ const t = Math.floor(k.t / ms) * ms; if (!cur || cur.t !== t){ if (cur) o.push(cur); cur = { t, o:k.o, h:k.h, l:k.l, c:k.c }; } else { if (k.h > cur.h) cur.h = k.h; if (k.l < cur.l) cur.l = k.l; cur.c = k.c; } }
  if (cur) o.push(cur); return o; };
async function sig(){
  const FROM = process.env.FROM, TO = process.env.TO;
  const { M, F:FUND } = await load(ymAdd(FROM, -3), ymAdd(TO, 1));
  const start = ymT(FROM), end = Math.min(ymT(ymAdd(TO, 1)), M[M.length - 1].t + 6e4);
  const D = { '1m':M }; for (const iv of ['3m', '5m', '15m', '1h', '4h']) D[iv] = agg(M, MS[iv]);
  const fAvg = FUND.length ? FUND.reduce((x, f) => x + f.r, 0) / FUND.length : 1e-4;
  const fundAt = (a, b) => { let s = 0; if (!FUND.length){ for (let t = Math.ceil(a / 288e5) * 288e5; t <= b; t += 288e5) s += fAvg; return s; } for (const f of FUND) if (f.t > a && f.t <= b) s += f.r; return s; };
  const i0 = M.findIndex(k => k.t >= start);
  const I = mkI({}), idx = {}; for (const iv of TF) idx[iv] = 0;
  const SG = []; let prev = false;
  for (let j = i0; j < M.length && M[j].t < end; j++){
    const T = M[j].t + 6e4; simNow = T + 1000; globalThis.__lp = M[j].c;
    const data = {};
    for (const iv of TF){
      const A = D[iv]; while (idx[iv] < A.length && A[idx[iv]].t + MS[iv] <= T) idx[iv]++;
      const closed = A.slice(Math.max(0, idx[iv] - 299), idx[iv]).map(k => ({ ...k }));
      const ot = Math.floor(T / MS[iv]) * MS[iv];
      if (ot < T){ let lo = j; while (lo > 0 && M[lo - 1].t >= ot) lo--; const seg = M.slice(lo, j + 1); let h = -Infinity, l = Infinity; for (const x of seg){ if (x.h > h) h = x.h; if (x.l < l) l = x.l; } closed.push({ t:ot, o:seg[0].o, h, l, c:M[j].c }); }
      data[iv] = closed.slice(-300);
    }
    I.setData(data);
    const o = I.calc(); if (!o){ prev = false; continue; }
    const isC = I.verdict(o)[0] === 4;
    if (isC && !prev){ const h = o.stops.find(x => x.h1); if (h && h.pct >= 0.15) SG.push({ j, t:T, d:o.dir, e:o.p, S:h.v }); }
    prev = isC;
  }
  console.log(`${FROM}~${TO}: signals ${SG.length}`);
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

  const res = { from:FROM, to:TO, start, end, sig:SG.length, v:{} };
  for (const v of VAR){
    const tr = []; let busy = 0;
    for (const s of SG){ if (s.t < busy) continue; const w = walk(s, v); if (!w) continue; busy = w.te; tr.push({ t:w.t, t0:w.t0, te:w.te, n:+w.n.toFixed(4), g:+w.g.toFixed(4), kd:w.kd }); }
    res.v[v.k] = tr;
  }
  fs.mkdirSync('out', { recursive:true }); fs.writeFileSync(`out/tpb-${FROM}.json`, JSON.stringify(res));
}
function sum(){
  const files = fs.readdirSync('out', { recursive:true }).filter(f => /tpb-.*\.json$/.test(f)).map(f => JSON.parse(fs.readFileSync('out/' + f, 'utf8'))).sort((a, b) => a.start - b.start);
  if (!files.length) throw new Error('no files');
  const start = files[0].start, end = files[files.length - 1].end, cut = start + (end - start) * 2 / 3;
  const days = (a, b) => (b - a) / 864e5, fm = x => (x >= 0 ? '+' : '') + x.toFixed(2), d9 = t => new RealDate(t + 9 * 36e5).toISOString().slice(0, 10);
  const st = v => { const n = v.length; if (!n) return null; let s = 0, pk = 0, dd = 0, run = 0, mr = 0;
    for (const x of v){ s += x.n; pk = Math.max(pk, s); dd = Math.max(dd, pk - s); run = x.n < 0 ? run + 1 : 0; mr = Math.max(mr, run); }
    const m = s / n, sd = Math.sqrt(v.reduce((a, x) => a + (x.n - m) ** 2, 0) / Math.max(1, n - 1));
    return { n, w:v.filter(x => x.n > 0).length / n, m, se:sd / Math.sqrt(n), s, dd, mr, hold:v.reduce((a, x) => a + (x.te - x.t0), 0) / n / 36e5, cap:v.filter(x => x.kd === 'cap').length / n }; };
  const cell = (z, dn) => z ? `${z.n}건(하루 ${(z.n / dn).toFixed(2)}) · 승률 ${Math.round(z.w * 100)}% · ${fm(z.m)}R ±${z.se.toFixed(2)} · 합 ${fm(z.s)}R · 최대 연속 손실 ${z.mr} · 최대 낙폭 ${z.dd.toFixed(1)}R · 평균 보유 ${z.hold.toFixed(1)}시간${z.cap ? ` · 시간 초과 ${Math.round(z.cap * 100)}%` : ''}` : '—';
  const L = [`데이터: 바이낸스 BTCUSDT 무기한 선물 1분봉 월별 아카이브 ${d9(start)}~${d9(end)} (한국 날짜). 3분·5분·15분·1시간·4시간봉은 1분봉을 묶음. 학습 = 앞 2/3 (~${d9(cut)}), 검증 = 뒤 1/3`,
    `조합: v1.5.0 대시보드(구간 1.5·4시간 ±2·15분 6봉·5분 20/3분 30·1시간 구름 손절 ≥0.15%·지정가 진입·경고 포함). 수수료 OKX VIP2 메이커 ${(MAKER * 100).toFixed(3)}%·테이커 ${(TAKER * 100).toFixed(3)}%, 펀딩비 = 바이낸스 기록. 최대 보유 ${CAP / 1440}일. 거래가 열려 있는 동안 새 신호는 건너뜀(해마다 따로 계산해서 해 경계만 예외)`,
    `신호 ${files.reduce((a, f) => a + f.sig, 0)}개 (해마다: ${files.map(f => f.from.slice(0, 4) + ' ' + f.sig).join(', ')})`, '',
    '| 익절 방식 | 학습(앞 2/3) | 검증(뒤 1/3) | 전체 |', '|---|---|---|---|'];
  const all = {};
  for (const v of VAR){ const tr = files.flatMap(f => f.v[v.k] || []).sort((a, b) => a.t - b.t); all[v.k] = tr;
    L.push(`| ${v.k} | ${cell(st(tr.filter(x => x.t < cut)), days(start, cut))} | ${cell(st(tr.filter(x => x.t >= cut)), days(cut, end))} | ${cell(st(tr), days(start, end))} |`); }
  const yrs = files.map(f => f.from.slice(0, 4));
  L.push('', '### 해마다 한 건당 순 R (건수)', '| 익절 방식 | ' + yrs.join(' | ') + ' |', '|---|' + yrs.map(() => '---|').join(''));
  for (const v of VAR) L.push(`| ${v.k} | ` + files.map(f => { const z = st(f.v[v.k] || []); return z ? `${fm(z.m)} (${z.n})` : '—'; }).join(' | ') + ' |');
  const outS = L.join('\n'); console.log(outS);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, outS + '\n');
}
(MODE2 === 'sum' ? Promise.resolve().then(sum) : sig()).catch(e => { console.error(e); process.exit(1); });
