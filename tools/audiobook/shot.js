// 逐状态截屏 worker：node shot.js <states.json> <outDir> [width] [height]
// 由 tools/render_audiobook.py 调用；用系统 Chrome（可用 CHROME_PATH 覆盖）。
const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');

(async () => {
  const [statesPath, outDir, wArg, hArg] = process.argv.slice(2);
  const W = parseInt(wArg || '1920', 10), H = parseInt(hArg || '1080', 10);
  const states = JSON.parse(fs.readFileSync(statesPath, 'utf8'));
  const chrome = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  const browser = await chromium.launch({
    executablePath: chrome, headless: true,
    args: ['--force-color-profile=srgb', '--disable-lcd-text', '--hide-scrollbars'],
  });
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const grain = process.env.AB_GRAIN; // 缺省用模板自带强度；'0' 关闭
  const bg = process.env.AB_BG || ''; // 背景图地址（file:// 或 http/https）；空 = 纯色底
  const bgop = process.env.AB_BGOP || '';
  let q = (grain !== undefined && grain !== '') ? ('?grain=' + encodeURIComponent(grain)) : '';
  if (bg) q += (q ? '&' : '?') + 'bg=' + encodeURIComponent(bg);
  if (bgop) q += '&bgop=' + encodeURIComponent(bgop);
  await page.goto('file://' + path.resolve(__dirname, 'template.html') + q, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready.then(() => true));
  if (bg) {
    const ok = await page.evaluate(u => new Promise(res => {
      const im = new Image();
      im.onload = () => res(im.naturalWidth > 0);
      im.onerror = () => res(false);
      im.src = u;
    }), bg);
    if (!ok) { console.error('BG_FAIL ' + bg); process.exit(2); }
    await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  }

  const overflow = [];
  for (let i = 0; i < states.length; i++) {
    const s = states[i];
    if (s.mode === undefined) { s.mode = 'page'; }
    await page.evaluate(st => window.setState(st), s);
    if (s.mode === 'page') {
      const o = await page.evaluate(() => {
        const m = document.querySelector('.main');
        const t = document.querySelector('.top');
        const b = document.querySelector('.bottom');
        const lastBlk = document.querySelector('.lines .blk:last-child') || document.querySelector('.lines');
        const r = lastBlk ? lastBlk.getBoundingClientRect() : null;
        const mb = m.getBoundingClientRect();
        return {
          sh: m.scrollHeight, ch: m.clientHeight, sw: m.scrollWidth, cw: m.clientWidth,
          lastBottom: r ? Math.round(r.bottom) : 0, mainBottom: Math.round(mb.bottom),
          topOverflow: t ? t.scrollWidth - t.clientWidth : 0,
          footOverflow: b ? b.scrollWidth - b.clientWidth : 0,
        };
      });
      if (o.sh > o.ch + 1 || o.sw > o.cw + 1 || o.lastBottom > o.mainBottom + 1 || o.topOverflow > 1 || o.footOverflow > 1) {
        overflow.push({ i, title: (s.page && (s.page.title || s.page.run)) || '', ...o });
      }
    }
    await page.screenshot({ path: path.join(outDir, String(i).padStart(4, '0') + '.png') });
  }
  if (overflow.length) console.log('OVERFLOW ' + JSON.stringify(overflow.slice(0, 6)) + ' total=' + overflow.length);
  else console.log('SHOTS_OK ' + states.length);
  await browser.close();
})().catch(e => { console.error('SHOT_FAIL', e); process.exit(1); });
