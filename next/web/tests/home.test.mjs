import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

// Render the app's real JSX without a browser, credentials or a network listener.
const vite = await createServer({
  server: { middlewareMode: true, ws: false, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true, include: [] },
  appType: 'custom',
})
after(() => vite.close())
const { Today } = await vite.ssrLoadModule('/src/DailyBriefing.jsx')
const { ActionProvider } = await vite.ssrLoadModule('/src/Actions.jsx')
const items = ['Survey design', 'Field notes'].map((title, i) => ({
  id: String(i), title, kind: 'revisit', reason: 'Saved last week',
}))

function render(data) {
  return renderToStaticMarkup(createElement(ActionProvider, { goals: [] },
    createElement(Today, { data: { history: [], ...data } })))
}

test('one visible idea, with a count for the rest', () => {
  const html = render({ items })
  assert.match(html, /Survey design/)
  assert.doesNotMatch(html, /Field notes/)
  assert.match(html, /Next briefing item, currently 1 of 2/)
})

test('a scheduled review appears before both suggestions', () => {
  const reviews = [{ id: 'r', title: 'Review the survey', review_on: '2026-12-17', sources: [] }]
  const html = render({ items, reviews })
  assert.match(html, /Review the survey/)
  assert.match(html, /Record outcome/)
  assert.match(html, /currently 1 of 3/)
  assert.doesNotMatch(html, /Survey design|Field notes/)
})

test('an empty library offers an import instead of a fabricated idea', () => {
  const html = render({ items: [], library_count: 0 })
  assert.match(html, /Save your first screenshot/)
  assert.doesNotMatch(html, /Next briefing item/)
})
