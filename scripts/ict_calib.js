// ICT 타점 빈도 맞추기(수동): index.html의 ICT 계산을 그대로 뽑아 바이낸스 실제 15분봉으로 하루 몇 번 나오는지 셈
// 실행: GitHub Actions 'ICT calib'(scripts/ict_calib.js를 바꿔 푸시하면 돎). 결과는 실행 화면 요약
const fs = require('fs');
const s = fs.readFileSync('index.html', 'utf8');
const piv = s.split('\n').find(l => l.includes('const pivots = s =>'));
const a = s.indexOf("        } else if (k === 'ict'){"), b = s.indexOf('          const mcol = up =>', a);
const body0 = s.slice(a + "        } else if (k === 'ict'){".length, b);
const KEY = "if (touch && (up ? px >= (ext + leg) / 2 : px <= (ext + leg) / 2)){ e = q; break; }";
if (!body0.includes(KEY)) throw new Error('filter line not found');
const FILT = {
  cur: KEY,
  fvgFar: "if (touch && (up ? f.hi >= (ext + leg) / 2 : f.lo <= (ext + leg) / 2)){ e = q; break; }",
  p382: "if (touch && (up ? px >= leg + (ext - leg) * .382 : px <= leg - (leg - ext) * .382)){ e = q; break; }",
  none: 'if (touch){ e = q; break; }',
};
async function klines(iv, days){
  const ms = { '1m':6e4, '3m':18e4, '5m':3e5, '15m':9e5, '30m':18e5, '1h':36e5, '2h':72e5, '4h':144e5, '12h':432e5, '1d':864e5 }[iv], need = Math.ceil(days * 864e5 / ms); let end = Date.now(), out = [];
  while (out.length < need){
    const r = await fetch(`https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=${iv}&limit=1000&endTime=${end}`); const j = await r.json();
    if (!Array.isArray(j) || !j.length) break; out = j.map(k => ({ t:k[0], o:+k[1], h:+k[2], l:+k[3], c:+k[4] })).concat(out); end = j[0][0] - 1;
  }
  return out.slice(-need);
}
(async () => {
  /* 수수료 포함 기대값·t값: 지정가 진입(메이커 0.02%) + 손절 시장가(테이커 0.05%)·목표 지정가(메이커 0.02%) → 왕복 0.07%·0.04%. 보수적으로 둘 다 0.1%로도 계산 */
  const lines = ['| 봉 | 기간 | 진입 수 | 하루 | 승률 | 평균 R(수수료 전) | 평균 R(실제 수수료) | t | 평균 R(수수료 0.1%) | t |', '|---|---|---|---|---|---|---|---|---|---|'];
  for (const [iv, days] of [['5m', 365], ['15m', 1095], ['30m', 1460], ['1h', 1825], ['2h', 2190], ['4h', 2555], ['12h', 2555], ['1d', 2555]]){
    const C = await klines(iv, days), g0 = 0, g1 = C.length, d = (C[g1 - 1].t - C[0].t) / 864e5;
    const fn2 = new Function('C', 'g0', 'g1', 'P_', piv + body0 + '; return ents;');
    const E = fn2(C, g0, g1, [3, 20, 30, 2]).filter(e => e.res);
    const st = arr => { const n = arr.length, m = arr.reduce((x, y) => x + y, 0) / (n || 1), sd = Math.sqrt(arr.reduce((x, y) => x + (y - m) ** 2, 0) / Math.max(1, n - 1)); return [m, n > 1 ? m / (sd / Math.sqrt(n)) : 0]; };
    const r0 = E.map(e => e.res > 0 ? 2 : -1), rk = E.map(e => (e.res > 0 ? 2 : -1) - e.p * (e.res > 0 ? 0.0004 : 0.0007) / Math.abs(e.sl - e.p)), r1 = E.map(e => (e.res > 0 ? 2 : -1) - e.p * 0.001 / Math.abs(e.sl - e.p));
    const [m0] = st(r0), [mk, tk] = st(rk), [m1, t1] = st(r1);
    lines.push(`| ${iv} | ${d.toFixed(0)}일 | ${E.length} | ${(E.length / d).toFixed(2)} | ${(100 * E.filter(e => e.res > 0).length / (E.length || 1)).toFixed(0)}% | ${m0.toFixed(3)} | ${mk.toFixed(3)} | ${tk.toFixed(2)} | ${m1.toFixed(3)} | ${t1.toFixed(2)} |`);
    console.log(lines[lines.length - 1]);
  }
  const out = lines.join('\n');
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## ICT 타점 봉별 수수료 포함 결과 (바이낸스 현물 BTCUSDT, 2R)\n\n' + out + '\n');
})();
