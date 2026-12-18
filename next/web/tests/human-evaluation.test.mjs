import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const vite = await createServer({
  cacheDir: 'node_modules/.vite-human-tests',
  server: { middlewareMode: true, ws: false, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true, include: [] },
  appType: 'custom',
})
after(() => vite.close())
const { EvaluationStage } = await vite.ssrLoadModule('/src/HumanEvaluation.jsx')

const metric = {
  before: { hit_at_1: 3, hit_at_5: 6, mrr_at_5: 0.375 },
  after: { hit_at_1: 5, hit_at_5: 7, mrr_at_5: 0.5 },
  improved: 4, tied: 7, regressed: 1,
}
const counts = { both: 5, ask_only: 1, library_only: 1, neither: 5 }
function render(status, overrides = {}, busy = false) {
  // Supply later-stage data too, to catch a UI that accidentally leaks hints or results.
  const state = {
    status, written: 12, labeled: 12, required: 12, unidentified: 1, library_size: 2,
    query: 'private <query>', original_ids: ['red', 'green'],
    results: {
      library: metric, ask: metric,
      overlap: { before: counts, after: { ...counts, both: 6, neither: 4 } },
    },
    ...overrides,
  }
  return renderToStaticMarkup(createElement(EvaluationStage, { state, busy }))
}

test('writing resumes with an empty field and no cues, originals or results', () => {
  const html = render('writing', { written: 11, labeled: 0 })
  assert.match(html, /11 of 12 saved/)
  assert.match(html, /autoComplete="off"/i)
  assert.match(html, /disabled="">Save search/)
  assert.doesNotMatch(html, /private|placeholder|<img|<table|Compare rankings/i)
})

test('labeling shows only the current phrase and unranked originals, with an explicit missing option', () => {
  const html = render('labeling', { labeled: 3 })
  assert.match(html, /private &lt;query&gt;/)
  assert.match(html, /3 of 12 saved/)
  assert.match(html, /\/api\/assets\/red\/image/)
  assert.match(html, /\/api\/assets\/green\/image/)
  assert.equal(html.match(/type="checkbox"/g).length, 2)
  assert.match(html, /loading="lazy"/)
  assert.match(html, /I can’t identify it/)
  assert.match(html, /disabled="">Save selection/)
  assert.doesNotMatch(html, /Save search|<table|Compare rankings/)
})

test('a changed library offers relabeling and blocks scoring', () => {
  const html = render('changed')
  assert.match(html, /Restart labeling/)
  assert.doesNotMatch(html, /Save search|<img|<table|Compare rankings/)
})

test('comparison is explicit after lock and disabled during scoring', () => {
  assert.match(render('locked'), /<button[^>]*>Compare rankings/)
  const busy = render('locked', {}, true)
  assert.match(busy, /disabled="">Comparing locally/)
  assert.doesNotMatch(busy, /private|<img|<table|Save selection/i)
})

test('the final view shows both rankings and overlap without raw pilot inputs', () => {
  const html = render('complete')
  assert.match(html, /12 searches · 2 screenshots/)
  assert.match(html, /1 of 12/)
  assert.match(html, /Library search/)
  assert.match(html, /Ask retrieval/)
  assert.match(html, /3\/12.*5\/12/)
  assert.match(html, /0\.3750.*0\.5000/)
  assert.match(html, /4 improved · 7 tied · 1 regressed/)
  assert.match(html, /Top five overlap/)
  assert.match(html, /Both<\/th><td>5<\/td><td>6<\/td>/)
  assert.doesNotMatch(html, /private|<img|<button|<input/i)
})
