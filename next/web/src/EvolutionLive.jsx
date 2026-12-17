import { useEffect, useRef, useState } from 'react'
import EvolutionArt from './EvolutionArt'
import { UseIdea } from './Actions'
import { PossibleImages, VisualMatch } from './VisualMatch'
import './EvolutionLive.css'

const nameOf = item => item.title || item.original_name || item.filename || 'Untitled screenshot'

// The library map is undirected. Its neighbors can be outside the search scope.
function neighborsOf(graph, id) {
  const nodes = new Map(graph.nodes.map(node => [node.id, node]))
  return graph.edges.filter(edge => edge.source === id || edge.target === id)
    .sort((a, b) => b.similarity - a.similarity)
    .slice(0, 3)
    .map(edge => ({ item: nodes.get(edge.source === id ? edge.target : edge.source), score: edge.similarity }))
}

function matchLabel(item) {
  if (item.match_type === 'visual') return 'Visual match'
  const topic = item.topic_match
  const text = topic ? topic.kind[0].toUpperCase() + topic.kind.slice(1) : [
    item.keyword_rank && 'Words #' + item.keyword_rank,
    item.semantic_rank && 'Meaning #' + item.semantic_rank,
  ].filter(Boolean).join(' · ')
  return [text, item.visual_match && 'Visual match'].filter(Boolean).join(' · ') || item.category
}

function Connections({ graph, item, onOpen, mapError }) {
  if (mapError) return <p>The map couldn’t load. Run the search again to retry.</p>
  if (!graph) return <p role="status">Checking the library map…</p>
  const neighbors = neighborsOf(graph, item.id)
  if (!neighbors.length) return <p>{item.embedding_status === 'ready'
    ? 'No other screenshot clears the map’s similarity threshold.'
    : 'The map needs a text embedding for this screenshot.'}</p>
  return <>
    <p>Closest links across the library. Scores measure text similarity.</p>
    <ul className="trace-branches">{neighbors.map(({ item: peer, score }) =>
      <li key={peer.id}>
        <button onClick={() => onOpen(peer)}>
          <strong>{score.toFixed(2)}</strong><span>{nameOf(peer)}</span>
        </button>
      </li>)}</ul>
    <small>A link suggests a connection. Only a cited passage supports an answer.</small>
  </>
}

export function SearchTrace({ result, graph, onOpen, onBrowse, mapError }) {
  const [selected, setSelected] = useState(0)
  const { page, term, category, unfiltered } = result
  const item = page.items[selected]
  const topic = item?.topic_match
  return <>
    <div className="trace-route" role="status">
      <span>{page.library_total_count} saved</span>
      <span>{unfiltered} {term ? 'matches' : 'available'}</span>
      {category !== 'all' && <span>{page.total_count} in {category}</span>}
      {item && <button className="link-button" onClick={() => onBrowse(term, category)}>View in My library →</button>}
    </div>
    {!item ? <p>{page.library_total_count === 0 ? 'Add a screenshot to try the live search.' :
      unfiltered ? 'No matches in this category. Try all categories.' : 'No matches. Try a shorter phrase or a word you saw in the screenshot.'}</p> :
      <div className="trace-flow">
        <section>
          <h3>1 · {topic ? 'Topic matches' : term ? 'Search results' : 'Recent saves'}</h3>
          <p>{topic ? 'Direct mentions, related text and map connections.' : term
            ? 'Search words, meaning and saved visual clues, then filter by category.'
            : 'Choose an original to follow through the library.'}</p>
          <ol className="trace-hits">
            {page.items.slice(0, 5).map((hit, i) =>
              <li key={hit.id}><button onClick={() => setSelected(i)} aria-pressed={i === selected}>
                <b>{i + 1}</b><span><strong>{nameOf(hit)}</strong><small>{matchLabel(hit)}</small></span>
              </button></li>)}
          </ol>
          {page.total_count > 5 && <small>Showing the first 5 of {page.total_count}.</small>}
        </section>
        <section>
          <h3>2 · Check the original</h3>
          <button className="trace-original" onClick={() => onOpen({ ...item, title: nameOf(item) })}>
            <img src={`/api/assets/${item.id}/image`} alt="" />
            <span>Open original ↗</span>
          </button>
          <p><strong>{item.category}</strong>{item.goal_name && ' · ' + item.goal_name}</p>
          <blockquote>{topic?.excerpt || item.extracted_text?.trim().slice(0, 220) || 'No readable text saved.'}
            {!topic?.excerpt && item.extracted_text?.trim().length > 220 && '…'}</blockquote>
          <VisualMatch match={item.visual_match} />
          {topic && <small>{topic.reason} {topic.via?.title}</small>}
          {item.match_type !== 'visual' && item.semantic_score != null && <small>Query similarity · {item.semantic_score.toFixed(2)}</small>}
          <UseIdea sources={[item]} goalId={item.goal_id} />
        </section>
        <section>
          <h3>3 · Follow the links</h3>
          <Connections graph={graph} mapError={mapError} item={item} onOpen={onOpen} />
        </section>
      </div>}
  </>
}

export function AnswerTrace({ result, onOpen, onBrowse }) {
  const { answer, sources, library_search: search, visual_matches } = result.reply
  return <div className="trace-flow trace-answer">
    <section>
      <h3>1 · Your question</h3>
      <p>{result.term}</p>
      <EvolutionArt kind="search" />
      <small>Ask can use visual clues to find screenshots. It checks saved text, notes and linked goals or projects for supporting passages.</small>
    </section>
    <section>
      <h3>2 · {search ? 'Browse request' : sources.length ? 'Cited passages' : 'No cited passages'}</h3>
      {search ? <button className="link-button" onClick={() => onBrowse(search.query, 'all')}>
        View {search.count} in My library →
      </button> : sources.length ? sources.map((source, i) =>
        <button className="trace-source" key={source.id} onClick={() => onOpen({ ...source, title: nameOf(source) })}>
          <strong>[{source.citation_number ?? i + 1}] {nameOf(source)} ↗</strong>
          <span>{source.excerpt}</span>
        </button>) : visual_matches?.length ? <PossibleImages matches={visual_matches} onOpen={onOpen} />
          : <p>MindVault returned no citations for this question.</p>}
    </section>
    <section>
      <h3>3 · MindVault’s reply</h3>
      <p className="trace-reply">{answer}</p>
      {!!sources.length && <small>Select a cited passage to check it against the original.</small>}
      {!!sources.length && !search && <UseIdea origin="answer" sources={sources} question={result.term} answer={answer}>
        Use this answer
      </UseIdea>}
    </section>
  </div>
}

function LibraryQuery({ api, askLibrary, categories, graph, mapError, refreshGraph, onOpen, onBrowse, mode }) {
  const [input, setInput] = useState('')
  const [category, setCategory] = useState('all')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef(null)
  const asking = mode === 'Ask'

  useEffect(() => () => request.current?.abort(), [])

  function clear() {
    request.current?.abort()
    setBusy(false)
    setError('')
    setResult(null)
  }

  async function run(term) {
    clear()
    const controller = new AbortController()
    request.current = controller
    const { signal } = controller
    setBusy(true)
    try {
      if (asking) {
        const reply = await askLibrary(term, signal)
        if (!signal.aborted) setResult({ term, reply })
      } else {
        const url = term ? '/api/search?' : '/api/assets?'
        const params = new URLSearchParams(term ? { q: term } : {})
        const get = query => api(url + query, { signal, cache: 'no-store' })
        // Reuse the first page unless the filter could hide an off-page hit.
        const all = await get(params)
        if (signal.aborted) return
        let page = all
        if (category !== 'all') {
          if (all.items.length === all.total_count) {
            const items = all.items.filter(hit => hit.category === category)
            page = { ...all, items, total_count: items.length }
          } else {
            params.set('category', category)
            page = await get(params)
          }
        }
        if (!signal.aborted) {
          refreshGraph()
          setResult({ term, page, category, unfiltered: all.total_count })
        }
      }
    } catch (err) {
      if (!signal.aborted) setError(err.message)
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  return <>
    <p>{asking ? 'Ask your whole library a question, then open the sources behind the reply.'
      : 'Pick a result to check its text, visual clues and connections.'}</p>
    <form onSubmit={event => { event.preventDefault(); run(input.trim()) }}>
      <input aria-label={asking ? 'Question for your library' : 'Search your library'} autoComplete="off"
        maxLength={asking ? 2000 : 300} placeholder={asking ? 'How long should the rice simmer?' : 'Try FDE, a recipe or a phrase…'}
        value={input} onChange={e => { clear(); setInput(e.target.value) }} />
      {!asking && <select aria-label="Filter results by category" value={category} onChange={e => { clear(); setCategory(e.target.value) }}>
        <option value="all">All categories</option>
        {categories.map(({ name }) => <option key={name} value={name}>{name}</option>)}
      </select>}
      <button type="submit" disabled={busy || (asking && !input.trim())}>
        {busy ? 'Running…' : asking ? 'Ask MindVault' : input.trim() ? 'Run search' : 'Show recent'}
      </button>
    </form>
    {busy && <p role="status">{asking ? 'Checking your library for evidence…' : 'Finding screenshots on your Mac…'}
      <button className="link-button" onClick={clear}>Cancel</button></p>}
    {error && <p role="alert">Couldn’t complete the request. {error}</p>}
    {!result && !busy && !error && <div className="trace-examples">
      <span>Try</span>
      {(asking ? ['What themes appear across my library?', 'What recipes did I save?'] : ['FDE', 'AI agents', 'rice']).map(example =>
        <button key={example} onClick={() => { setInput(example); run(example) }}>{example}</button>)}
    </div>}
    {result && <>
      {asking ? <AnswerTrace result={result} onOpen={onOpen} onBrowse={onBrowse} />
        : <SearchTrace result={result} graph={graph} mapError={mapError} onOpen={onOpen} onBrowse={onBrowse} />}
      <button className="link-button" onClick={() => { clear(); setInput(''); setCategory('all') }}>Clear results</button>
    </>}
  </>
}

export default function EvolutionLive({ mode, setMode, ...props }) {
  return <section className="evo-live" aria-label="Try it live">
    <div className="trace-intro">
      <h2>Try it live</h2>
      <div role="group" aria-label="Library tool">
        {['Search', 'Ask'].map(tool => <button key={tool} aria-pressed={tool === mode}
          onClick={() => setMode(tool)}>{tool}</button>)}
      </div>
    </div>
    <LibraryQuery key={mode} mode={mode} {...props} />
  </section>
}
