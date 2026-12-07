// Runs the browser test pages headlessly (jsdom) and fails on any failing check.
//   npm install --no-save jsdom && node tests/run-html-tests.js
const { JSDOM } = require('jsdom');
const path = require('path');

async function run(file, check) {
  const dom = await JSDOM.fromFile(path.join(__dirname, file), { runScripts: 'dangerously', resources: 'usable' });
  await new Promise(res => (dom.window.document.readyState === 'complete' ? res() : dom.window.addEventListener('load', res)));
  const out = check(dom.window);
  console.log(`${out.ok ? 'PASS' : 'FAIL'}  ${file}: ${out.text}`);
  if (!out.ok) (out.details || []).forEach(d => console.log('   ', d));
  return out.ok;
}

(async () => {
  const results = [
    await run('matching.html', w => {
      const t = w.testResults;
      return { ok: !!t && t.failed === 0 && t.passed > 0, text: t ? `${t.passed} passed, ${t.failed} failed` : 'no results (page script failed)',
               details: t && t.failures.map(f => `${f.title} (got ${JSON.stringify(f.got)}, expected ${JSON.stringify(f.want)})`) };
    }),
    // The held-out set is a measurement, so CI only guards against a regression below its recorded score (40/40).
    await run('fresh-set.html', w => {
      const s = w.freshScore;
      return { ok: !!s && s.correct === '40/40', text: s ? `correct ${s.correct}, matches found ${s.shouldMatchFound}, false matches ${s.falseMatches}` : 'no results (page script failed)' };
    }),
  ];
  process.exit(results.every(Boolean) ? 0 : 1);
})();
