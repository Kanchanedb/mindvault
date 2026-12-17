import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import './Actions.css'

const Workflow = createContext(null)
const kinds = { task: 'Task', decision: 'Decision', draft: 'Draft', experiment: 'Experiment' }
const prompts = {
  task: 'What is the next step? How will you know it’s done?',
  decision: 'What options are you considering? What will guide the decision?',
  draft: 'Write the draft here. Nothing will be sent.',
  experiment: 'What will you try, and how will you measure the result?',
}
const stages = { open: 'In progress', pending_review: 'Awaiting review', completed: 'Completed', cancelled: 'Cancelled' }
const outcomes = { worked: 'Worked', partial: 'Partially worked', didnt_work: 'Didn’t work' }
export const origins = {
  actions: 'Actions', library: 'My library', topic: 'Topic', recommendation: 'Goal results',
  briefing: 'Daily briefing', answer: 'Ask your library',
}

function send(method, payload) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }
}

function shortDate(value) {
  if (!value) return ''
  return new Date(value.length === 10 ? value + 'T12:00:00' : value)
    .toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

function nextWeek() {
  const date = new Date()
  date.setDate(date.getDate() + 7)
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-')
}

function label(source) {
  return source.title || source.filename || source.original_name || 'Untitled screenshot'
}

// A single editor handles every entry point. Nothing is saved by opening it.
export function UseIdea({ sources, origin = 'library', goalId, answer, question, children, className = 'quiet-button' }) {
  const flow = useContext(Workflow)
  if (!flow) return null
  return <button type="button" className={className + ' use-idea'} onClick={() =>
    flow.open({ sources, origin, goalId, answer, question })}>{children || 'Use this idea'}</button>
}

export function ActionProvider({ api, goals, onChanged, onOpen, onView, children }) {
  const [editor, setEditor] = useState(null)
  const [message, setMessage] = useState('')
  const [revision, setRevision] = useState(0)

  function saved(text) {
    setEditor(null)
    setRevision(n => n + 1)
    setMessage(text)
    onChanged()
  }
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(''), 6000)
    return () => clearTimeout(timer)
  }, [message, revision])

  const flow = { api, goals, revision, open: setEditor, saved, onOpen, onView }
  return <Workflow.Provider value={flow}>
    {children}
    {editor && <ActionDialog editor={editor} close={() => setEditor(null)} />}
    {message && <div className="action-toast" role="status">
      <span>{message}</span>
      <button type="button" onClick={() => { setMessage(''); onView() }}>View actions</button>
      <button type="button" aria-label="Dismiss confirmation" onClick={() => setMessage('')}>×</button>
    </div>}
  </Workflow.Provider>
}

function SourcePicker({ selected, change }) {
  const { api } = useContext(Workflow)
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setData(null)
    setError('')
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ q: query, page: String(page), sort_by: query ? 'relevance' : 'newest' })
      api('/api/assets?' + params, { signal }).then(result => { if (!signal.aborted) setData(result) })
        .catch(err => { if (!signal.aborted) setError(err.message) })
    }, query ? 300 : 0)
    return () => { clearTimeout(timer); controller.abort() }
  }, [api, query, page])
  return <div className="action-picker">
    <input type="search" aria-label="Find screenshots" placeholder="Find screenshots"
      maxLength={300} value={query} onChange={e => { setQuery(e.target.value); setPage(1) }}
      onKeyDown={e => { if (e.key === 'Enter') e.preventDefault() }} />
    {error ? <p role="alert">{error}</p> : !data ? <p role="status">Looking through your library…</p>
      : data.items.length === 0 ? <p>{query ? 'No matching screenshots.' : 'Add a screenshot in My library first.'}</p>
        : <div className="action-options">
          {data.items.map(item => {
            const checked = selected.some(s => s.id === item.id)
            return <label key={item.id}>
              <input type="checkbox" checked={checked} disabled={!checked && selected.length >= 20}
                onChange={() => change(checked ? selected.filter(s => s.id !== item.id) : [...selected, item])} />
              <img loading="lazy" src={'/api/assets/' + item.id + '/image'} alt="" />
              <span>{label(item)}</span>
            </label>
          })}
        </div>}
    {data?.page_count > 1 && <div className="action-row">
      <button className="plain-button" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
      <span>{page} of {data.page_count}</span>
      <button className="plain-button" type="button" disabled={page >= data.page_count} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </div>
}

function SourceLinks({ item }) {
  const { onOpen } = useContext(Workflow)
  const missing = item.source_count - item.sources.length
  return <div className="action-sources">
    {item.sources.map(s => <button type="button" key={s.id} onClick={() => onOpen(s, item.goal_id)}>
      <img loading="lazy" src={'/api/assets/' + s.id + '/image'} alt="" />
      <span>{s.citation && '[' + s.citation + '] '}{label(s)}</span>
    </button>)}
    {missing > 0 && <small>{missing} deleted {missing === 1 ? 'source' : 'sources'}{item.origin === 'answer' && ' · Saved answer removed'}</small>}
  </div>
}

function ActionDialog({ editor, close }) {
  const dialog = useRef(null)
  const [saving, setSaving] = useState(false)
  const { item, review } = editor
  const heading = review ? 'How did it work out?' : item ? 'Edit action' : 'Create action'
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])
  return <dialog className="action-dialog" aria-labelledby="action-dialog-title" ref={dialog}
    onCancel={e => { e.preventDefault(); if (!saving) close() }}>
    <div className="action-dialog-head">
      <h2 id="action-dialog-title">{heading}</h2>
      <button type="button" className="plain-button" disabled={saving} onClick={close} aria-label="Close action dialog">×</button>
    </div>
    {review ? <OutcomeForm item={item} close={close} saving={saving} setSaving={setSaving} />
      : <ActionForm editor={editor} close={close} saving={saving} setSaving={setSaving} />}
  </dialog>
}

function ActionForm({ editor, close, saving, setSaving }) {
  const { api, goals, saved } = useContext(Workflow)
  const { item, origin, question, answer } = editor
  const [id] = useState(() => item?.id || crypto.randomUUID())
  const [sources, setSources] = useState(item?.sources || editor.sources)
  const [picking, setPicking] = useState(!sources.length && !item)
  const [kind, setKind] = useState(item?.kind || 'task')
  const [title, setTitle] = useState(item?.title || '')
  const [details, setDetails] = useState(item?.details || '')
  const [goalId, setGoalId] = useState(item?.goal_id || editor.goalId || '')
  const [reviewOn, setReviewOn] = useState(item ? item.review_on || '' : nextWeek)
  const [proposal, setProposal] = useState(null)
  const [suggesting, setSuggesting] = useState(false)
  const busy = saving || suggesting
  const [error, setError] = useState('')
  const fixed = item || origin === 'answer'
  const context = {
    kind, source_ids: sources.map(s => s.id), goal_id: goalId || null, origin, question, answer,
    citations: answer ? sources.map((s, i) => s.citation_number ?? i + 1) : [],
  }

  async function suggest() {
    setError('')
    setSuggesting(true)
    try {
      setProposal(await api('/api/actions/suggest', send('POST', context)))
    } catch (err) { setError(err.message) }
    finally { setSuggesting(false) }
  }

  async function save(e) {
    e.preventDefault()
    if (busy || !title.trim() || (!item && !sources.length)) return
    setError('')
    setSaving(true)
    const fields = { kind, title, details, goal_id: goalId || null, review_on: reviewOn || null }
    try {
      if (item) await api('/api/actions/' + id, send('PUT', { ...fields, version: item.version }))
      else await api('/api/actions', send('POST', { ...context, ...fields, id }))
      saved(item ? 'Action updated.' : kinds[kind] + ' saved on your Mac.')
    } catch (err) { setError(err.message); setSaving(false) }
  }

  return <form onSubmit={save}>
    <div className="action-scroll" tabIndex={0} role="region" aria-label="Action details">
    <fieldset disabled={busy} className="action-body">
      <div className="action-types" role="group" aria-label="Action type">
        {Object.entries(kinds).map(([key, name]) => <button type="button" key={key} aria-pressed={kind === key}
          onClick={() => { setKind(key); setProposal(null) }}>{name}</button>)}
      </div>
      <div>
        <div className="action-row">
          <strong>{sources.length ? 'Sources (' + sources.length + ')' : 'Choose a screenshot'}</strong>
          {!fixed && <button type="button" className="link-button" onClick={() => setPicking(!picking)}>
            {picking ? 'Close picker' : '＋ Add sources'}</button>}
        </div>
        <div className="action-selected">
          {sources.map((s, i) => <span key={s.id}>
            <img src={'/api/assets/' + s.id + '/image'} alt="" loading="lazy" />
            <span>{answer && '[' + (s.citation_number ?? i + 1) + '] '}{label(s)}</span>
            {!fixed && <button type="button" className="plain-button" aria-label={'Remove ' + label(s)}
              onClick={() => { setSources(sources.filter(x => x.id !== s.id)); setProposal(null) }}>×</button>}
          </span>)}
        </div>
        {answer && <details className="action-answer"><summary>Included with this action · Question and cited answer</summary>
          <strong>{question}</strong><p>{answer}</p></details>}
        {picking && <SourcePicker selected={sources} change={next => { setSources(next); setProposal(null) }} />}
      </div>
      <div className="action-fields">
        <label>Goal or project (optional)
          <select value={goalId} onChange={e => { setGoalId(e.target.value); setProposal(null) }}>
            <option value="">No link</option>
            {goals.map(g => <option value={g.id} key={g.id}>{g.kind === 'project' ? 'Project' : 'Goal'} · {g.name}</option>)}
          </select>
        </label>
        <label>Review date (optional)
          <input type="date" value={reviewOn} onChange={e => setReviewOn(e.target.value)} />
        </label>
      </div>
      {!item && <div className="action-proposal">
        <button type="button" className="link-button" disabled={!sources.length} onClick={suggest}>
          {suggesting ? 'Preparing a suggestion on your Mac…' : '✳ Suggest ' + (kind === 'experiment' ? 'an ' : 'a ') + kinds[kind].toLowerCase() + ' with local AI'}
        </button>
        {proposal && <div role="status">
          <small>{proposal.via === 'template' ? 'AI suggestion unavailable. Here’s a template you can fill in.' : 'Local suggestion · Check the details before saving.'}</small>
          <h3>{proposal.title}</h3><p>{proposal.details}</p>
          <button className="quiet-button" type="button" onClick={() => {
            setTitle(proposal.title); setDetails(proposal.details); setProposal(null)
          }}>{title || details ? 'Replace title and details' : 'Use suggestion'}</button>
        </div>}
      </div>}
      <label>Title<input required maxLength={180} value={title} placeholder={'Give this ' + kinds[kind].toLowerCase() + ' a name'}
        onChange={e => setTitle(e.target.value)} /></label>
      <label>{kind === 'draft' ? 'Draft text' : 'Details'}
        <textarea rows={5} value={details} maxLength={12000} placeholder={prompts[kind]} onChange={e => setDetails(e.target.value)} />
      </label>
      <small>{reviewOn ? 'This action will appear in Today’s briefing when its review is due.' : 'No reminder scheduled. Review this action any time in Actions.'}</small>
    </fieldset>
    </div>
    <FormFooter error={error} close={close} saving={saving} disabled={busy || !title.trim() || (!item && !sources.length)}
      label={item ? 'Save changes' : 'Create action'} />
  </form>
}

function FormFooter({ error, close, disabled, label, saving }) {
  return <div className="action-form-footer">
    {error && <p role="alert">{error}</p>}
    <button type="button" className="plain-button" disabled={saving} onClick={close}>Cancel</button>
    <button type="submit" className="primary-button" disabled={disabled}>{saving ? 'Saving…' : label}</button>
  </div>
}

function OutcomeForm({ item, close, saving, setSaving }) {
  const { api, saved } = useContext(Workflow)
  const [outcome, setOutcome] = useState(item.outcome || '')
  const [result, setResult] = useState(item.result)
  const [learn, setLearn] = useState(item.learn)
  const [error, setError] = useState('')

  async function save(e) {
    e.preventDefault()
    if (!outcome || saving) return
    setSaving(true)
    try {
      await api('/api/actions/' + item.id + '/state', send('POST', {
        version: item.version, action: 'outcome', outcome, result,
        learn: Boolean(learn && outcome !== 'partial' && item.sources.length),
      }))
      saved('Outcome recorded. You can review it in Analytics.')
    } catch (err) { setError(err.message); setSaving(false) }
  }

  return <form onSubmit={save}>
    <div className="action-scroll" tabIndex={0} role="region" aria-label="Outcome details">
    <fieldset disabled={saving} className="action-body">
      <div><strong>{item.title}</strong>{item.details && <p>{item.details}</p>}</div>
      <SourceLinks item={item} />
      <div className="action-types outcome-types" role="group" aria-label="Outcome">
        {Object.entries(outcomes).map(([key, name]) => <button type="button" key={key} aria-pressed={key === outcome}
          onClick={() => { if (outcome !== key) setLearn(false); setOutcome(key) }}>{name}</button>)}
      </div>
      {outcome && outcome !== 'partial' && item.sources.length > 0 && <label className="action-learn">
        <input type="checkbox" checked={learn} onChange={e => setLearn(e.target.checked)} />
        Give similar ideas {outcome === 'worked' ? 'higher' : 'lower'} priority in {item.goal_name ? 'suggestions for ' + item.goal_name : 'future daily briefings'}.
      </label>}
      <label>What happened? (optional)
        <textarea value={result} maxLength={4000} rows={4} placeholder="What changed? What would you try again?"
          onChange={e => setResult(e.target.value)} />
      </label>
      {item.status === 'open' && <small>Saving an outcome also marks this action done.</small>}
    </fieldset>
    </div>
    <FormFooter close={close} error={error} disabled={!outcome || saving} saving={saving} label="Save outcome" />
  </form>
}

export function RecordOutcome({ item, className, disabled }) {
  const { open } = useContext(Workflow)
  return <button type="button" className={className} disabled={disabled}
    onClick={() => open({ item, review: true })}>{item.outcome ? 'Edit outcome' : 'Record outcome'}</button>
}

export function ActionControls({ item, compact, onBusyChange }) {
  const { api, saved, open, onView } = useContext(Workflow)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = ['open', 'pending_review'].includes(item.status)
  async function change(action, message) {
    if (action === 'delete' && !window.confirm('Permanently delete this action and its outcome? Your screenshots stay in My library.')) return
    if (action === 'reopen' && item.outcome && !window.confirm('Reopen this action? This clears the recorded result and its effect on suggestions.')) return
    setBusy(true)
    onBusyChange?.(true)
    setError('')
    const base = '/api/actions/' + item.id
    try {
      if (action === 'delete') await api(base + '?version=' + item.version, { method: 'DELETE' })
      else await api(base + '/state', send('POST', { action, version: item.version }))
      saved(message)
    } catch (err) { setError(err.message) }
    finally { setBusy(false); onBusyChange?.(false) }
  }

  return <>
    <div className="action-row">
      {item.status === 'open' && <button className="primary-button" disabled={busy}
        onClick={() => change('done', 'Done. Record the outcome when you know the result.')}>Mark done</button>}
      {!compact && item.status !== 'cancelled' && <RecordOutcome item={item} disabled={busy}
        className={item.status === 'pending_review' ? 'primary-button' : 'quiet-button'} />}
      {item.due && <button className="plain-button" disabled={busy}
        onClick={() => change('remind_later', 'Review moved to next week.')}>Remind in 7 days</button>}
      {compact ? <button className="link-button" disabled={busy} onClick={onView}>All actions →</button> : <>
        {active && <button className="plain-button" disabled={busy} onClick={() => open({ item })}>Edit</button>}
        {item.status === 'open' ? <button className="plain-button" disabled={busy}
          onClick={() => change('cancel', 'Action cancelled. You can reopen it in Actions.')}>Cancel action</button>
          : <button className="plain-button" disabled={busy}
            onClick={() => change('reopen', 'Action reopened for review in a week.')}>Reopen</button>}
        <button className="plain-button action-delete" disabled={busy} onClick={() => change('delete', 'Action deleted.')}>Delete</button>
      </>}
    </div>
    {error && <p role="alert">{error}</p>}
  </>
}

function ActionCard({ item }) {
  const [copyStatus, setCopyStatus] = useState('')
  async function copyDraft() {
    try {
      await navigator.clipboard.writeText(item.details)
      setCopyStatus('Copied')
    } catch { setCopyStatus('Select the draft text to copy it manually.') }
  }
  return <article className="action-card">
    <div className="action-labels">
      <span className={'stage-' + item.status}>{stages[item.status]}</span>
      <span>{kinds[item.kind]}</span>
      {item.goal_name && <span className="action-goal">{item.goal_name}</span>}
      {item.review_on && ['open', 'pending_review'].includes(item.status) &&
        <span className={item.due ? 'is-due' : ''}>{item.due ? 'Review due' : 'Review'} · {shortDate(item.review_on)}</span>}
    </div>
    <h3>{item.title}</h3>
    {item.details && <p className="action-content">{item.details}</p>}
    {item.kind === 'draft' && item.details && <div className="action-row">
      <button type="button" className="link-button" onClick={copyDraft}>Copy draft</button>
      <span role="status">{copyStatus}</span>
    </div>}
    <small>From {origins[item.origin]} · Created {shortDate(item.created_at)}
      {item.done_at && ' · Done ' + shortDate(item.done_at)}</small>
    {item.answer && <details className="action-answer">
      <summary>Original answer · {item.question}</summary><p>{item.answer}</p>
    </details>}
    <SourceLinks item={item} />
    {item.outcome && <div className={'action-result outcome-' + item.outcome}>
      <strong>{outcomes[item.outcome]}</strong> · {shortDate(item.reviewed_at)}
      {item.result && <p>{item.result}</p>}
      {item.learn && item.sources.length > 0 && <small>Shared with {item.goal_name ? 'suggestions for ' + item.goal_name : 'daily briefings'}</small>}
    </div>}
    <ActionControls item={item} />
  </article>
}

export function ActionsPage() {
  const { api, goals, revision } = useContext(Workflow)
  const [items, setItems] = useState([])
  const [status, setStatus] = useState('all')
  const [goal, setGoal] = useState('')
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const sequence = useRef(0)
  const load = useCallback(async () => {
    const token = ++sequence.current
    setLoading(true)
    try {
      const data = await api('/api/actions', { cache: 'no-store' })
      if (token === sequence.current) { setItems(data.items); setError('') }
    } catch (err) {
      if (token === sequence.current) setError(err.message)
    } finally { if (token === sequence.current) setLoading(false) }
  }, [api])
  useEffect(() => {
    load()
    const sync = () => { if (!document.hidden) load() }
    window.addEventListener('focus', sync)
    document.addEventListener('visibilitychange', sync)
    return () => {
      ++sequence.current
      window.removeEventListener('focus', sync)
      document.removeEventListener('visibilitychange', sync)
    }
  }, [load, revision])

  const search = query.trim().toLowerCase()
  const matches = items.filter(item => (!goal || goal === item.goal_id) && (!search ||
    [item.title, item.details, item.result, item.goal_name, item.question, item.answer, kinds[item.kind], origins[item.origin],
      outcomes[item.outcome], ...item.sources.flatMap(s => [s.title, s.filename])].join(' ').toLowerCase().includes(search)))
  const byStatus = key => matches.filter(item => key === 'all' || (key === 'due' ? item.due : key === item.status))
  const visible = byStatus(status)
  return <section className="action-page" aria-label="Your actions" aria-busy={loading}>
    <div className="action-toolbar">
      <p>Turn saved ideas into something you can try. Record the result when you’re ready.</p>
      <UseIdea sources={[]} origin="actions" className="primary-button">＋ New action</UseIdea>
    </div>
    <div className="action-fields">
      <input type="search" aria-label="Search actions" placeholder="Search actions, sources and outcomes"
        value={query} onChange={e => setQuery(e.target.value)} />
      <select aria-label="Filter by goal or project" value={goal} onChange={e => setGoal(e.target.value)}>
        <option value="">All goals and projects</option>
        {goals.map(g => <option key={g.id} value={g.id}>{g.kind === 'project' ? 'Project' : 'Goal'} · {g.name}</option>)}
      </select>
      <button className="quiet-button" disabled={loading} onClick={load}>Refresh</button>
    </div>
    <div className="action-tabs" role="group" aria-label="Filter actions">
      {Object.entries({ all: 'All', due: 'Due', ...stages }).map(([key, name]) =>
        <button key={key} aria-pressed={status === key} onClick={() => setStatus(key)}>
          {name} <span>{byStatus(key).length}</span>
        </button>)}
    </div>
    {error && <p role="alert">{error} Try refreshing.</p>}
    {!error && (loading && !items.length ? <p role="status">Loading actions…</p> : !items.length ?
      <div className="action-card action-empty">
        <h2>What would you like to put into practice?</h2>
        <p>Choose New action to select screenshots or look for Use this idea in My library, Home and cited answers.</p>
        <p>Start with a task, decision, draft or experiment. A review date brings it back to your daily briefing.</p>
      </div> : !visible.length ? <div className="action-card">
        <p>No actions match these filters.</p>
        <button className="link-button" onClick={() => { setGoal(''); setQuery(''); setStatus('all') }}>Show all actions</button>
      </div> : visible.map(item => <ActionCard item={item} key={item.id + '-' + item.version} />))}
  </section>
}
