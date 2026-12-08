import { chromium } from 'playwright'
const [src, out] = process.argv.slice(2)
const b = await chromium.launch({ args: ['--disable-gpu'] }); const p = await b.newPage({ viewport: { width: 1400, height: 1000 } })
await p.goto('file://' + src); await p.waitForTimeout(500); await p.screenshot({ path: out, timeout: 60000 }); await b.close()
