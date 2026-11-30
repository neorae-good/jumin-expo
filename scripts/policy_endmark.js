// 생활공감정책 film: closing mark layer (transparent PNG): "생활공감정책 참여단" + thin blue line, and the 경상남도 logo
//   node scripts/policy_endmark.js -> parts/policy/endmark_text.png, parts/policy/endmark_logo.png (1920x1080, alpha)
const { chromium } = require('playwright'); const fs = require('fs'), path = require('path');
const ROOT = path.resolve(__dirname, '..'), P = path.join(ROOT, 'parts', 'policy'), F = f => 'file://' + path.join(ROOT, f);
const css = `@font-face { font-family: "Gowun"; src: url("${F('fonts_dl/gowun/GowunBatang-Bold.ttf')}"); font-weight: 700; }
*{margin:0;padding:0;box-sizing:border-box} html,body{width:1920px;height:1080px;overflow:hidden;background:transparent}
#t{position:absolute;left:0;right:0;top:400px;text-align:center}
#t .m{font-family:Gowun;font-weight:700;font-size:112px;color:#1f3a6b;letter-spacing:.01em}
#t .line{width:520px;height:3px;margin:30px auto 0;background:linear-gradient(90deg,rgba(31,58,107,0),#2f6fb8,rgba(31,58,107,0))}
#logo{position:absolute;left:50%;top:700px;width:330px;margin-left:-165px}`;
const pages = { text: `<div id="t"><div class="m">생활공감정책 참여단</div><div class="line"></div></div>`,
                logo: `<img id="logo" src="${F('video/assets/img/gn_logo_color.svg')}">` };
(async () => { const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
  for (const [k, body] of Object.entries(pages)) { const tmp = path.join(P, `_em_${k}.html`);
    fs.writeFileSync(tmp, `<!doctype html><meta charset="utf-8"><style>${css}</style>${body}`);
    await p.goto('file://' + tmp); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(300);
    await p.screenshot({ path: path.join(P, `endmark_${k}.png`), omitBackground: true }); fs.unlinkSync(tmp); }
  await b.close(); console.log('ok'); })();
