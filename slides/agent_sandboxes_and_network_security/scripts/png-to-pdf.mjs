// Combine the PNGs from `slidev export --format png` into one PDF, one slide per page.
// Used by `make slides/export-sharp`: Chromium's vector PDF embeds the deck's web fonts and the
// d2 diagrams' fonts as Type 3, which many viewers render soft; full-resolution images don't.
// Usage: node scripts/png-to-pdf.mjs <png-dir> <out.pdf>
import { chromium } from 'playwright-chromium'
import { readdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const [dir, out] = process.argv.slice(2)
if (!dir || !out) {
  console.error('usage: node scripts/png-to-pdf.mjs <png-dir> <out.pdf>')
  process.exit(2)
}
const pngs = readdirSync(dir).filter((f) => f.endsWith('.png'))
  .sort((a, b) => parseInt(a, 10) - parseInt(b, 10))
if (!pngs.length) {
  console.error(`no PNGs in ${dir}`)
  process.exit(1)
}

// Slidev's canvas is 980x552 (16:9); each PDF page is that size, the image fills it.
const W = 980, H = 552
const imgs = pngs.map((f) => `<img src="${f}">`).join('')
const html = `<!doctype html><style>
  @page { size: ${W}px ${H}px; margin: 0 }
  html, body { margin: 0 }
  img { display: block; width: ${W}px; height: ${H}px; break-after: page }
</style>${imgs}`

const browser = await chromium.launch()
const page = await browser.newPage()
// Written next to the PNGs and opened as a file, so the relative image paths load
// (a page made with setContent may not load file:// images).
const htmlPath = resolve(dir, 'index.html')
writeFileSync(htmlPath, html)
await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'load' })
const broken = await page.$$eval('img', (els) => els.filter((i) => !i.naturalWidth).length)
if (broken) throw new Error(`${broken} images failed to load`)
await page.pdf({ path: out, width: `${W}px`, height: `${H}px`, printBackground: true })
await browser.close()
console.log(`${out}: ${pngs.length} pages`)
