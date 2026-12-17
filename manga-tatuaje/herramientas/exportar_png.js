// Exporta cada SVG de ../diseño a PNG (2x) en ../diseño/png.  Uso: node exportar_png.js
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
(async () => {
  const dir = path.join(__dirname, '..', 'diseño');
  const b = await chromium.launch();
  const p = await b.newPage({ deviceScaleFactor: 2 });
  for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.svg')).sort()) {
    await p.goto('file://' + path.join(dir, f));
    await (await p.$('svg')).screenshot({ path: path.join(dir, 'png', f.replace('.svg', '.png')) });
    console.log('png', f);
  }
  await b.close();
})();
