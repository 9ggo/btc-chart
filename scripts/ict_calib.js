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
  const ms = { '5m':3e5, '15m':9e5, '1h':36e5 }[iv], need = Math.ceil(days * 864e5 / ms); let end = Date.now(), out = [];
  while (out.length < need){
    const r = await fetch(`https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=${iv}&limit=1000&endTime=${end}`); const j = await r.json();
    if (!Array.isArray(j) || !j.length) break; out = j.map(k => ({ t:k[0], o:+k[1], h:+k[2], l:+k[3], c:+k[4] })).concat(out); end = j[0][0] - 1;
  }
  return out.slice(-need);
}
(async () => {
  const lines = ['| iv | swing | filter | opp cancel | entries/day | win | loss | open |', '|---|---|---|---|---|---|---|---|'];
  for (const [iv, days] of [['15m', 60], ['5m', 20]]){
    const C = await klines(iv, days), g0 = 0, g1 = C.length;
    for (const sw of [2, 3]) for (const [fn, fl] of Object.entries(FILT)) for (const opp of [true, false]){
      let body = body0.replace(KEY, fl); if (!opp) body = body.replace('if (opp){ dead = true; break; }', '');
      const fn2 = new Function('C', 'g0', 'g1', 'P_', piv + body + '; return ents;');
      const ents = fn2(C, g0, g1, [sw, 20, 30, 2]);
      const w = ents.filter(e => e.res > 0).length, l = ents.filter(e => e.res < 0).length;
      lines.push(`| ${iv} | ${sw} | ${fn} | ${opp ? 'on' : 'off'} | ${(ents.length / days).toFixed(2)} | ${w} | ${l} | ${ents.length - w - l} |`);
    }
  }
  const out = lines.join('\n'); console.log(out);
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, '## ICT entries per day (Binance spot BTCUSDT)\n\n' + out + '\n');
})();
