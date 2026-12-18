// Optional offline raster export. Only use with your own render_pair.py outputs.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
async function run(dir) {
  const data = JSON.parse(fs.readFileSync(path.join(dir, 'sources.json'), 'utf8'));
  const output = {};
  const browser = await chromium.launch({executablePath: process.env.DIGEST_CHROMIUM || undefined});
  try {
    for (const name of ['01-light.svg','02-deep.svg']) {
      const file = path.join(dir,name);
      if (crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex') !== data.sha256[name])
        throw Error('SVG changed since preview');
      const page = await browser.newPage({deviceScaleFactor:1.5, offline:true, javaScriptEnabled:false});
      await page.goto(pathToFileURL(file).href);
      const size = await page.evaluate(() => {
        const root = document.documentElement;
        return {width:root.width.baseVal.value, height:root.height.baseVal.value};
      });
      await page.setViewportSize(size);
      await page.evaluate(async () => {
        await document.fonts.ready;
        const boxes = [];
        for (const t of document.querySelectorAll('text')) {
          const max = Number(t.dataset.max), width = t.getComputedTextLength();
          if (width > max + 1) throw Error('Shorten text at y='+t.getAttribute('y'));
          const r = t.getBoundingClientRect();
          if (r.left < 0 || r.right > innerWidth || r.top < 0 || r.bottom > innerHeight ||
              boxes.some(b => Math.min(b.right,r.right)-Math.max(b.left,r.left)>2 &&
                              Math.min(b.bottom,r.bottom)-Math.max(b.top,r.top)>3))
            throw Error('Check text positions at y='+t.getAttribute('y'));
          boxes.push(r);
        }
      });
      output[name.replace('.svg','.png')] = await page.screenshot();
      await page.close();
    }
  } finally { await browser.close(); }
  const dest = path.join(dir, 'png');
  fs.mkdirSync(dest, {mode:0o700});
  for (const [name, bytes] of Object.entries(output))
    fs.writeFileSync(path.join(dest,name),bytes,{mode:0o600,flag:'wx'});
}
run(process.argv[2]).catch(e=>{ console.error(e.message); process.exitCode=1; });
