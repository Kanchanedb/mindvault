import { useEffect, useState } from 'react'
import { CategoryForm } from './CategoryReview'
import './CategoryIdeas.css'

const endpoint = '/api/categories/discovery'

export function useCategoryIdeas(api, view, total, scan) {
  const [record, setRecord] = useState(null)
  const [error, setError] = useState('')
  const [generation, setGeneration] = useState(0)
  const refresh = () => setGeneration(n => n + 1)
  useEffect(() => {
    if (!view) {
      setRecord(null)
      setError('')
      return
    }
    const controller = new AbortController()
    const sync = () => { if (!document.hidden) refresh() }
    document.addEventListener('visibilitychange', sync)
    api(endpoint, { cache: 'no-store', signal: controller.signal }).then(result => {
      if (controller.signal.aborted) return
      setRecord(result)
      setError('')
    }).catch(err => { if (!controller.signal.aborted) setError(err.message) })
    return () => {
      controller.abort()
      document.removeEventListener('visibilitychange', sync)
    }
  }, [api, view, total, scan, generation])

  const ideas = record?.items || []
  return { ideas, loading: !record && !error, error, refresh,
    count: ideas.filter(idea => !idea.hidden).length }
}

function Evidence({ idea, onOpen }) {
  return <details className="idea-evidence">
    <summary>See {idea.examples.length} screenshots</summary>
    <div>{idea.examples.map(example =>
      <button type="button" key={example.id} onClick={() => onOpen(example)}>
        <img alt="" loading="lazy" src={'/api/assets/' + example.id + '/image'} />
        <span><b>{example.title}</b><small>{example.category}{example.protected && ' · Confirmed'}</small></span>
      </button>)}</div>
  </details>
}

export default function CategoryIdeas({ api, discovery, onOpen, onChange, onReview }) {
  const { ideas, loading, error, refresh, count } = discovery
  const [names, setNames] = useState({})
  const [naming, setNaming] = useState(false)
  const [draft, setDraft] = useState(null)
  const [busy, setBusy] = useState(false)
  const [issue, setIssue] = useState('')
  const [notice, setNotice] = useState(null)
  const hidden = ideas.filter(item => item.hidden)
  const key = ideas.filter(item => !item.hidden).map(item => item.id).join(',')

  useEffect(() => {
    if (!key) return
    const controller = new AbortController()
    setNaming(true)
    api(endpoint + '/names', { method: 'POST', signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setNames(result.names) })
      .catch(() => { if (!controller.signal.aborted) setNames({}) })
      .finally(() => { if (!controller.signal.aborted) setNaming(false) })
    return () => controller.abort()
  }, [api, key])

  async function change(idea, action, fields) {
    setIssue('')
    setNotice(null)
    setBusy(true)
    try {
      const create = action === 'create'
      const result = await api(create ? '/api/categories' : endpoint, {
        method: create ? 'POST' : 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(create ? { ...fields, discovery_id: idea.id } : { id: idea.id, action }),
      })
      setDraft(null)
      if (create) {
        setNotice({ text: result.name + ' created. Existing screenshots stayed in place.', name: result.name })
        await onChange()
      } else {
        setNotice({ text: action === 'hide' ? 'Idea hidden. You can restore it below.' : 'Idea restored.' })
      }
    } catch (err) {
      setIssue(err.message)
    } finally {
      refresh()
      setBusy(false)
    }
  }

  function card(idea) {
    const title = names[idea.id] || idea.name
    return <article key={idea.id} className="idea-card">
      <div className="idea-heading">
        <h3>{title}</h3>
        <small>{names[idea.id] ? 'Local AI name' : 'Shared terms'}</small>
      </div>
      <p>{idea.examples.length} distinct screenshots · {idea.eligible} open for review</p>
      <p className="idea-echo">Shared words in these screenshots</p>
      <ul>{idea.keywords.slice(0, 5).map((word, index) =>
        <li key={word}>{word} <b>{idea.support[index]}</b></li>)}</ul>
      <Evidence idea={idea} onOpen={onOpen} />
      <div className="category-buttons">
        {idea.hidden
          ? <button className="quiet-button" disabled={busy} onClick={() => change(idea, 'restore')}>Restore idea</button>
          : <>
            <button className="quiet-button" disabled={busy} onClick={() => {
              setDraft({ ...idea, name: title }); setNotice(null); setIssue('')
            }}>Review & create</button>
            <button className="plain-button" disabled={busy} onClick={() => change(idea, 'hide')}>Hide idea</button>
          </>}
      </div>
    </article>
  }

  return <section className="category-ideas" aria-label="Category ideas" aria-busy={busy}>
    <div className="idea-heading"><h2>Category ideas</h2>
      {!draft && <button className="link-button" disabled={busy} onClick={refresh}>Check again</button>}
    </div>
    <p>MindVault looks for recurring subjects across at least three distinct screenshots. You choose which categories to create.</p>
    {loading && <p role="status">Looking for related screenshots…</p>}
    {error && <p role="alert">{error} <button className="link-button" onClick={refresh}>Retry</button></p>}
    {issue && <p role="alert">{issue}</p>}
    {notice && <div role="status" className="category-notice">{notice.text}
      {notice.name && <button className="link-button" onClick={() => onReview(notice.name)}>Review matches</button>}
    </div>}
    {draft ? <>
      <Evidence idea={draft} onOpen={onOpen} />
      <CategoryForm api={api} idea={draft} onSave={fields => change(draft, 'create', fields)}
        onCancel={() => { setDraft(null); setIssue('') }} />
    </> : <>
      {key && naming && <p role="status">Refining names on your Mac…</p>}
      {!count && !loading && !error && <p className="ideas-empty">No new groups to suggest yet. New screenshots and edits will be checked automatically.</p>}
      <div className="idea-grid">{ideas.filter(item => !item.hidden).map(card)}</div>
      {!!hidden.length && <details className="idea-hidden">
        <summary>Hidden ideas ({hidden.length})</summary>
        <div className="idea-grid">{hidden.map(card)}</div>
      </details>}
    </>}
  </section>
}
