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
const VAR = [
  ['지금 규칙 (구간 0.3 ATR, 비용 0.1%)', 0.3, 0.1],
  ['비용 0.04%', 0.3, 0.04],
  ['구간 0.6 ATR + 비용 0.04%', 0.6, 0.04],
  ['구간 1.0 ATR + 비용 0.04%', 1.0, 0.04],
];
const mkI = (near, cost) => {
  let code = blk; const A1 = 'near = h1.at * 0.3', A2 = 'const D0 = { cost:0.1 }';
  if (!code.includes(A1) || !code.includes(A2)) throw new Error('variant anchor');
  code = code.replace(A1, 'near = h1.at * ' + near).replace(A2, 'const D0 = { cost:' + cost + ' }');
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
(async () => {
  const end = Math.floor(realNow() / 6e4) * 6e4, start = end - DAYS * 864e5;
  const D = {};
  for (const iv of ['4h', '1h', '5m', '3m', '1m']) D[iv] = await klines(iv, start - 310 * MS[iv], end);
  console.log('source', SRC, Object.entries(D).map(([k, v]) => k + ':' + v.length).join(' '));
  const M = D['1m'], CMP = [];
  for (const [vn, near, cost] of VAR){
  const __I = mkI(near, cost), idx = {}; for (const iv of ['4h', '1h', '5m', '3m']) idx[iv] = 0;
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
  CMP.push(`| ${vn} | ${tot('cand')} | ${qc.mean} | ${K.length - qc.zero}/${K.length} | ${qc.max} | ${tot('candL')}/${tot('candS')} | ${tot('clean')} | ${qh.mean} |`);
  }
  const cmp = ['| 조건 | 진입 후보 합계 | 하루 평균 | 나온 날 | 하루 최대 | 롱/숏 | 경고 없음 | 노란 테두리 하루 평균 |', '|---|---|---|---|---|---|---|---|', ...CMP].join('\n');
  console.log('\n### 비교\n' + cmp);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## 비교\n\n' + cmp + '\n');
})();
