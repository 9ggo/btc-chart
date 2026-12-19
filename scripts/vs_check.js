// 거래량 폭발봉(volspike.html) 재검증(수동, GitHub Actions 'Volume spike check'): 화면의 compute()를 그대로 뽑아
// 바이낸스 BTCUSDT 무기한 선물 1시간봉(data.binance.vision 월별, 2019-09~) + Coin Metrics 거래소 보유량(onchain.py와 같은 계산)으로 돌림.
// 해마다·규칙을 만든 뒤 구간(2026-06~)·필터를 하나씩 뺀 변형을 비교. 수수료·미끄러짐은 화면과 같게(편도 0.05%+0.02%)
const fs = require('fs'), { execSync } = require('child_process');
const html = fs.readFileSync('volspike.html', 'utf8');
const a = html.indexOf('function compute('), b = html.indexOf('/* ---------- 데이터');
if (a < 0 || b < 0) throw new Error('compute not found');
const head = 'var H = 3600000, H4 = 4 * H, FEE = 0.0005, SLIP = 0.0002, HOLD = 12;\n';
const mk = src => new Function(head + src + '\nreturn compute;')();
const base = html.slice(a, b);
const V = {
  '지금 규칙(추세+온체인)': mk(base),
  '온체인 필터 뺌': mk(base.replace('var ocOk = oc ?', 'var ocOk = true; var ocOk0 = oc ?')),
  '추세 필터 뺌': mk(base.replace('trend === dir && ocOk', 'true && ocOk')),
  '둘 다 뺌(폭발봉만)': mk(base.replace('var ocOk = oc ?', 'var ocOk = true; var ocOk0 = oc ?').replace('trend === dir && ocOk', 'true && ocOk')),
  '비교: 폭발봉 없이 하루 한 번 추세 방향(00시 UTC)': mk(base.replace('var sig = spike && dir !== 0 && trend === dir && ocOk ? dir : 0;', 'var sig = (b.t % 86400000 === 0) && trend !== 0 ? trend : 0;')),
};
const ymAdd = (ym, k) => { let [y, m] = ym.split('-').map(Number); m += k; while (m > 12){ m -= 12; y++; } return `${y}-${String(m).padStart(2, '0')}`; };
async function get(url){ for (let i = 0; i < 5; i++){ try { const r = await fetch(url, { headers:{ 'user-agent':'btc-chart-vscheck' } }); if (r.status === 404) return null; if (!r.ok) throw new Error('HTTP ' + r.status); return Buffer.from(await r.arrayBuffer()); } catch (e){ console.log('retry', url, e.message); await new Promise(r => setTimeout(r, 2000 * (i + 1))); } } throw new Error('fail ' + url); }
async function bars(){
  const out = new Map(), now = new Date(), last = `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, '0')}`;
  for (let ym = '2019-09'; ym < last; ym = ymAdd(ym, 1)){
    const z = await get(`https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-${ym}.zip`); if (!z) continue;
    fs.writeFileSync('/tmp/k.zip', z);
    for (const ln of execSync('unzip -p /tmp/k.zip', { maxBuffer:1 << 28 }).toString().split('\n')){ const x = ln.split(','); const t = +x[0]; if (!(t > 0)) continue;
      out.set(t, { t, o:+x[1], h:+x[2], l:+x[3], c:+x[4], qv:+x[7], ct:+x[6] }); }
  }
  return [...out.values()].sort((p, q) => p.t - q.t);
}
async function oc(){
  let url = 'https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=SplyExNtv&frequency=1d&page_size=10000&start_time=2017-01-01', rows = [];
  while (url){ const d = JSON.parse((await get(url)).toString()); rows = rows.concat(d.data || []); url = d.next_page_url; }
  const s = rows.filter(r => r.SplyExNtv).map(r => [r.time.slice(0, 10), +r.SplyExNtv]).sort();
  const chg = s.map((r, i) => i >= 30 ? r[1] / s[i - 30][1] - 1 : null), res = [];
  for (let i = 0; i < s.length; i++){ if (chg[i] === null) continue;
    const win = chg.slice(Math.max(0, i - 364), i + 1).filter(c => c !== null); if (win.length < 200) continue;
    const less = win.filter(w => w < chg[i]).length, eq = win.filter(w => w === chg[i]).length;
    const d = new Date(s[i][0] + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + 2);
    res.push({ date:s[i][0], pct:(less + (eq + 1) / 2) / win.length, usable_from:d.toISOString().slice(0, 10) + 'T00:00Z' }); }
  return res;
}
const st = T => { const n = T.length; if (!n) return null; const m = T.reduce((x, t) => x + t.R, 0) / n; const sd = Math.sqrt(T.reduce((x, t) => x + (t.R - m) ** 2, 0) / Math.max(1, n - 1));
  let s = 0, pk = 0, dd = 0; for (const t of T){ s += t.R; pk = Math.max(pk, s); dd = Math.max(dd, pk - s); }
  return { n, m, t:m / (sd / Math.sqrt(n)), w:T.filter(t => t.R > 0).length / n, s, dd }; };
const f = (x, d = 2) => (x >= 0 ? '+' : '') + x.toFixed(d);
const cell = z => z ? `${z.n}건 · ${f(z.m)}R (t ${f(z.t, 1)}) · 승률 ${Math.round(z.w * 100)}% · 합 ${f(z.s, 1)}R · 낙폭 ${z.dd.toFixed(1)}R` : '—';
(async () => {
  const B = await bars(), O = await oc();
  const L = [`데이터: 바이낸스 선물 1시간봉 ${B.length}개 ${new Date(B[0].t).toISOString().slice(0, 10)} ~ ${new Date(B[B.length - 1].t).toISOString().slice(0, 10)}, 거래소 보유량 ${O.length}일`, ''];
  const P = [['2020~2023 (규칙 고른 구간)', '2020-01-01', '2024-01-01'], ['2024.1~2026.5 (기존 시험 구간)', '2024-01-01', '2026-06-01'], ['2026.6~ (규칙 만든 뒤, 처음 보는 데이터)', '2026-06-01', '2100-01-01'], ['전체 2020~', '2020-01-01', '2100-01-01']];
  L.push('| 변형 | ' + P.map(p => p[0]).join(' | ') + ' |', '|---|' + P.map(() => '---|').join(''));
  const yrs = {};
  for (const [k, fn] of Object.entries(V)){
    const T = fn(B, O).trades.filter(t => t.R !== undefined);
    L.push(`| ${k} | ` + P.map(([, x, y]) => cell(st(T.filter(t => t.t >= Date.parse(x) && t.t < Date.parse(y))))).join(' | ') + ' |');
    yrs[k] = T;
  }
  L.push('', '### 해마다 (지금 규칙 / 둘 다 뺌)', '| 해 | 지금 규칙 | 폭발봉만 |', '|---|---|---|');
  for (let y = 2020; y <= 2026; y++){ const g = k => st(yrs[k].filter(t => new Date(t.t).getUTCFullYear() === y)); L.push(`| ${y} | ${cell(g('지금 규칙(추세+온체인)'))} | ${cell(g('둘 다 뺌(폭발봉만)'))} |`); }
  const s = L.join('\n'); console.log(s); if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, s + '\n');
})().catch(e => { console.error(e); process.exit(1); });
