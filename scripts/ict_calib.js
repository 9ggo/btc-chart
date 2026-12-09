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
  /* 상위 봉 추세와 같은 방향(순추세) vs 반대(역추세): 상위 봉 = 기본 봉을 묶어 만든 봉, 추세 = 마지막으로 마감된 상위 봉 종가가 그 봉들의 EMA50 위면 상승·아래면 하락 */
  const HT = { '5m':['1h', 12], '15m':['4h', 16], '30m':['4h', 8], '1h':['1d', 24], '2h':['1d', 12], '4h':['1d', 6] };
  const st = arr => { const n = arr.length, m = arr.reduce((x, y) => x + y, 0) / (n || 1), sd = Math.sqrt(arr.reduce((x, y) => x + (y - m) ** 2, 0) / Math.max(1, n - 1)); return [m, n > 1 ? m / (sd / Math.sqrt(n)) : 0]; };
  const lines = ['| 봉 | 상위 봉 | 구분 | 진입 수 | 승률 | 평균 R(수수료 전) | 평균 R(수수료 0.1%) | t |', '|---|---|---|---|---|---|---|---|'];
  for (const [iv, days] of [['5m', 365], ['15m', 1095], ['30m', 1460], ['1h', 1825], ['2h', 2190], ['4h', 2555]]){
    const C = await klines(iv, days), g0 = 0, g1 = C.length, [hn, k] = HT[iv];
    const fn2 = new Function('C', 'g0', 'g1', 'P_', piv + body0 + '; return ents;');
    const E = fn2(C, g0, g1, [3, 20, 30, 2]).filter(e => e.res);
    /* 상위 봉: UTC 기준으로 k개씩 묶음, 각 봉 끝 시각과 종가 → EMA50 */
    const step = C[1].t - C[0].t, span = step * k, H = [];
    for (const c of C){ const b = Math.floor(c.t / span) * span; if (!H.length || H[H.length - 1].b !== b) H.push({ b, c:c.c }); else H[H.length - 1].c = c.c; }
    let ema = null; const al = 2 / 51; for (const h of H){ ema = ema == null ? h.c : ema + al * (h.c - ema); h.e = ema; h.end = h.b + span; }
    const trendAt = t => { let lo = 0, hi = H.length - 1, r = -1; while (lo <= hi){ const m = (lo + hi) >> 1; if (H[m].end <= t){ r = m; lo = m + 1; } else hi = m - 1; } return r < 50 ? 0 : (H[r].c > H[r].e ? 1 : -1); };
    const grp = { '순추세':[], '역추세':[] };
    for (const e of E){ const tr = trendAt(C[e.g].t); if (!tr) continue; grp[(e.up ? 1 : -1) === tr ? '순추세' : '역추세'].push(e); }
    for (const [nm, A] of Object.entries(grp)){
      const r0 = A.map(e => e.res > 0 ? 2 : -1), r1 = A.map(e => (e.res > 0 ? 2 : -1) - e.p * 0.001 / Math.abs(e.sl - e.p)), [m0] = st(r0), [m1, t1] = st(r1);
      lines.push(`| ${iv} | ${hn} | ${nm} | ${A.length} | ${(100 * A.filter(e => e.res > 0).length / (A.length || 1)).toFixed(0)}% | ${m0.toFixed(3)} | ${m1.toFixed(3)} | ${t1.toFixed(2)} |`);
      console.log(lines[lines.length - 1]);
    }
  }
  const out = lines.join('\n');
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## ICT 타점: 상위 봉 순추세 vs 역추세 (바이낸스 현물 BTCUSDT, 2R)\n\n' + out + '\n');
})();
