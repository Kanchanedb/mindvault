import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const vite = await createServer({
  // Node runs each test file in parallel. Avoid sharing the home suite's Vite cache.
  cacheDir: 'node_modules/.vite-visual-tests',
  server: { middlewareMode: true, ws: false, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true, include: [] },
  appType: 'custom',
})
after(() => vite.close())

const { ActionProvider } = await vite.ssrLoadModule('/src/Actions.jsx')
const { AssetCard, ReplyDetails } = await vite.ssrLoadModule('/src/App.jsx')
const { SearchTrace, AnswerTrace } = await vite.ssrLoadModule('/src/EvolutionLive.jsx')
const item = {
  id: 'poster', original_name: 'dinner.png', title: '', match_type: 'visual',
  visual_match: { method: 'terms', description: 'A <blue> bowl', topics: ['Rice'], titles: ['Sunday menu'] },
}
const question = 'How long does the rice in the blue bowl cook?'

// Mount the real provider so an accidental action button is visible in the HTML.
function render(component, props) {
  return renderToStaticMarkup(createElement(ActionProvider, { goals: [] }, createElement(component, props)))
}

function searchViews(asset) {
  const page = { items: [asset], total_count: 1, library_total_count: 1 }
  return [
    render(AssetCard, { asset, showMatchIndicator: true }),
    render(SearchTrace, { result: { term: 'blue bowl', page, category: 'all', unfiltered: 1 } }),
  ]
}

function answerViews(overrides = {}) {
  const reply = { answer: 'Insufficient evidence.', sources: [], visual_matches: [item], ...overrides }
  return [
    render(ReplyDetails, { reply, question }),
    render(AnswerTrace, { result: { term: question, reply } }),
  ]
}

test('a visual-only result explains the generated clues without a text score', () => {
  for (const html of searchViews({ ...item, match_score: -0.1, semantic_score: 0, semantic_rank: 1 })) {
    assert.match(html, /Visual match · words/)
    assert.match(html, /Local AI interpretation/)
    assert.match(html, /A &lt;blue&gt; bowl/)
    assert.match(html, /Sunday menu/)
    assert.match(html, /Rice/)
    assert.doesNotMatch(html, /match-meter|semantic match|Query similarity|Meaning #1/)
  }
})

test('a mixed result keeps the text match and shows the visual clue separately', () => {
  const asset = {
    ...item, match_type: 'exact', keyword_rank: 1, extracted_text: 'Simmer for 15 minutes.',
    visual_match: { ...item.visual_match, method: 'both' },
  }
  const [card, trace] = searchViews(asset)
  assert.match(card, /Exact text match/)
  assert.match(trace, /Words #1 · Visual match/)
  for (const html of [card, trace]) {
    assert.match(html, /Simmer for 15 minutes/)
    assert.match(html, /Visual match · words and meaning/)
  }
  for (const html of searchViews({ ...asset, visual_match: undefined })) {
    assert.doesNotMatch(html, /Visual match|Local AI interpretation/)
  }
})

test('an unanswered question offers originals without citations or actions', () => {
  const match = { ...item, visual_match: { ...item.visual_match, method: 'similarity' } }
  for (const html of answerViews({ visual_matches: [match] })) {
    assert.match(html, /Possible images · Uncited/)
    assert.match(html, /Visual match · meaning/)
    assert.match(html, /dinner.png/)
    assert.match(html, /Open original/)
    assert.match(html, /\/api\/assets\/poster\/image/)
    assert.doesNotMatch(html, /\[1\]|class="citation|trace-source|use-idea|Use this answer/)
  }
})

test('cited answers and browse requests never mix in possible images', () => {
  const source = { id: 'recipe', title: 'Recipe', citation_number: 2, excerpt: 'Cook for 15 min' }
  for (const html of answerViews({ answer: '15 min [2]', sources: [source] })) {
    assert.match(html, /\[2\] Recipe/)
    assert.match(html, /Use this answer/)
    assert.doesNotMatch(html, /Possible images|dinner.png/)
  }
  for (const html of answerViews({ library_search: { query: 'rice', count: 4 } })) {
    assert.match(html, /4 in My library/)
    assert.doesNotMatch(html, /Possible images|dinner.png|use-idea/)
  }
})
