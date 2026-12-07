// Opens every slide of the built deck and fails on anything that would show up as a broken
// slide in the talk: a JavaScript error, a console error, a missing file (a diagram SVG that
// wasn't committed, say), an image or inline SVG that didn't load, or a slide with nothing on it.
import { expect, test, type Page } from '@playwright/test'

// Headless Chromium refuses Slidev's request to keep the screen awake. Harmless.
const IGNORED = [/Wake Lock/i]

function watch(page: Page): string[] {
  const problems: string[] = []
  const origin = new URL(test.info().project.use.baseURL!).origin
  const note = (msg: string) => { if (!IGNORED.some(re => re.test(msg))) problems.push(msg) }
  page.on('pageerror', e => note(`JavaScript error: ${e.message}`))
  page.on('console', m => { if (m.type() === 'error') note(`console error: ${m.text()}`) })
  // Only the deck's own files: a slow external font or CDN shouldn't fail the build.
  // A <video> with preload="metadata" asks for the whole file, reads the header and cancels the
  // rest (net::ERR_ABORTED): normal, not a failure. Broken videos are caught below instead.
  page.on('requestfailed', r => {
    const aborted = r.resourceType() === 'media' && r.failure()?.errorText === 'net::ERR_ABORTED'
    if (r.url().startsWith(origin) && !aborted) note(`request failed: ${r.url()}`)
  })
  page.on('response', r => { if (r.url().startsWith(origin) && r.status() >= 400) note(`HTTP ${r.status()}: ${r.url()}`) })
  return problems
}

async function slideCount(page: Page): Promise<number> {
  await page.goto('overview')   // relative, so the test also works under a base path such as /agent_sandboxes/
  const slides = page.locator('[data-slidev-no]')
  await expect(slides.first()).toBeVisible()
  return slides.count()
}

test('every slide renders without errors', async ({ page }) => {
  const problems = watch(page)
  const total = await slideCount(page)
  expect(total, 'the overview lists no slides').toBeGreaterThan(0)

  for (let no = 1; no <= total; no++) {
    await test.step(`slide ${no}`, async () => {
      const before = problems.length
      await page.goto(`${no}`)
      const slide = page.locator(`[data-slidev-no="${no}"]`).first()
      await expect(slide, `slide ${no} not shown`).toBeVisible()
      await page.waitForLoadState('networkidle')

      const content = await slide.evaluate(el => ({
        text: (el as HTMLElement).innerText.trim().length,
        media: el.querySelectorAll('img, svg, video, iframe, canvas').length,
        broken: [...el.querySelectorAll('img')]
          .filter(img => !img.complete || img.naturalWidth === 0)
          .map(img => img.getAttribute('src')),
        // <InlineSvg> fetches its file; a missing one comes back as index.html with status 200
        // (the single-page-app fallback, here and on Netlify), so check an <svg> arrived.
        emptySvgs: [...el.querySelectorAll('.inline-svg')].filter(div => !div.querySelector('svg')).length,
        // A missing video also comes back as index.html (status 200), which the browser can't
        // decode: the element reports an error, or no source it can use (networkState 3).
        brokenVideos: [...el.querySelectorAll('video')]
          .filter(v => v.error !== null || v.networkState === HTMLMediaElement.NETWORK_NO_SOURCE)
          .map(v => v.currentSrc || v.querySelector('source')?.getAttribute('src')),
      }))
      expect.soft(content.text + content.media, `slide ${no} is empty`).toBeGreaterThan(0)
      expect.soft(content.broken, `slide ${no} has images that didn't load`).toEqual([])
      expect.soft(content.emptySvgs, `slide ${no} has <InlineSvg> diagrams that didn't load`).toBe(0)
      expect.soft(content.brokenVideos, `slide ${no} has videos that didn't load`).toEqual([])
      expect.soft(problems.slice(before), `slide ${no}`).toEqual([])
    })
  }
})
