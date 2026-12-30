// Song lines and the title as transparent 1280x720 pictures for rough.py.
// usage: node labels.js labels.json outdir      labels.json: [{"id", "text", "dir": "rtl"|"ltr", "kind": "line"|"title", "sub"}]
const { chromium } = require('playwright'); const fs = require('fs'), path = require('path');
(async () => {
  const [list, out] = [JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), process.argv[3]]; fs.mkdirSync(out, { recursive: true });
  const css = fs.readFileSync(path.join(__dirname, '../pdf/fonts/fonts.css'), 'utf8').replace(/url\((['"]?)([^)'"]+)\1\)/g, (m, q, u) => `url(data:font/woff2;base64,${fs.readFileSync(path.join(__dirname, '../pdf/fonts', path.basename(u))).toString('base64')})`);
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1280, height: 720 } });
  await p.setContent(`<style>${css}
    body{margin:0;width:1280px;height:720px;position:relative;font-family:"Frank Ruhl Libre",serif;background:transparent}
    .line{position:absolute;left:50%;bottom:34px;transform:translateX(-50%);width:max-content;max-width:1080px;padding:9px 30px 12px;border-radius:14px;background:rgba(251,246,236,.93);color:#24305E;font-weight:500;font-size:34px;line-height:1.3;text-align:center;box-shadow:0 3px 14px rgba(40,28,8,.28)}
    .title{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#24305E}
    .title b{font-weight:900;font-size:104px;line-height:1.05}.title span{font-weight:500;font-size:36px;color:#7A4E05}
  </style><div id=x></div>`);
  await p.evaluate(() => document.fonts.ready);
  for (const l of list) {
    await p.evaluate(l => { const x = document.getElementById('x'); x.innerHTML = ''; const d = document.createElement('div'); d.className = l.kind || 'line'; d.dir = l.dir || 'rtl';
      if (l.kind === 'title') { const t = document.createElement('b'), s = document.createElement('span'); t.textContent = l.text; s.textContent = l.sub || ''; d.append(t, s); if (l.style) d.style.cssText = l.style; } else d.textContent = l.text; x.append(d); }, l);
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: path.join(out, l.id + '.png'), omitBackground: true });
  }
  await b.close(); console.log(list.length + ' labels');
})();
