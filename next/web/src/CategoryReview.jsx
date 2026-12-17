import { useEffect, useRef, useState } from 'react'
import './CategoryReview.css'

function request(method, body) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

function RuleSuggestions({ api, name, description, words, setDescription, setKeywords, automatic, disabled }) {
  const [draft, setDraft] = useState(null)
  const [loading, setLoading] = useState(false)
  const [issue, setIssue] = useState('')
  const pending = useRef(null)
  const latest = useRef(null)
  latest.current = { name, description, keywords: words }

  async function suggest() {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    setIssue('')
    setLoading(true)
    try {
      const result = await api('/api/categories/suggest', {
        ...request('POST', latest.current), signal: controller.signal,
      })
      if (!controller.signal.aborted) setDraft(result)
    } catch (err) {
      if (!controller.signal.aborted) setIssue(err.message)
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  useEffect(() => {
    setDraft(null)
    setIssue('')
    setLoading(false)
    const timer = automatic && name && !disabled
      ? setTimeout(() => { if (!pending.current) suggest() }, 1100)
      : null
    return () => {
      clearTimeout(timer)
      pending.current?.abort()
      pending.current = null
    }
  }, [name, automatic, disabled])

  if (!name || disabled) return null
  const known = new Set(words.map(w => w.toLowerCase()))
  const additions = draft?.keywords.filter(w => !known.has(w.toLowerCase())) || []
  const add = items => setKeywords([...words, ...items].slice(0, 30).join(', '))
  return <section className="rule-draft" aria-label="Suggested matching rules">
    <div className="category-buttons">
      <button type="button" className="link-button" disabled={loading} onClick={suggest}>
        {loading ? 'Drafting on your Mac…' : draft ? 'Suggest again' : 'Suggest with local AI'}
      </button>
      {draft && <button type="button" className="plain-button" onClick={() => setDraft(null)}>Dismiss</button>}
    </div>
    {issue && <p role="status">{issue}</p>}
    {draft && <div aria-live="polite">
      <strong>{draft.source === 'local_model' ? 'Local AI draft' : 'Recurring terms · Local model unavailable'}</strong>
      <p>{draft.examples.length ? `Based on ${draft.examples.length} confirmed screenshot${draft.examples.length === 1 ? '' : 's'}.` : 'Based on the category name and any details you entered.'} Choose what to use, then save.</p>
      {draft.examples.length > 0 && <details>
        <summary>View examples</summary>
        {draft.examples.map(example => <div key={example.id} className="rule-example">
          <img loading="lazy" src={`/api/assets/${example.id}/image`} alt="" />
          <span>{example.title}</span>
        </div>)}
      </details>}
      {draft.description && <>
        <p className="draft-text">{draft.description}</p>
        <button type="button" className="quiet-button" disabled={draft.description === description}
          onClick={() => setDescription(draft.description)}>
          {draft.description === description ? 'Description added' : description ? 'Replace description' : 'Use description'}
        </button>
      </>}
      {additions.length > 0 && <div className="draft-chips">
        {additions.map(keyword => <button key={keyword} type="button" disabled={words.length >= 30}
          onClick={() => add([keyword])}>+ {keyword}</button>)}
        {additions.length > 1 && additions.length + words.length <= 30 &&
          <button className="link-button" type="button" onClick={() => add(additions)}>Add all keywords</button>}
      </div>}
      {words.length >= 30 && <p>Remove a keyword before adding another.</p>}
    </div>}
  </section>
}

export function ConfidenceDetails({ profile }) {
  const policy = profile.confidence_policy
  if (!policy) return null
  const levels = { standard: 'Standard', careful: 'Careful', strict: 'Strict', supported: 'More flexible' }
  const { baseline, replay, positive, negative, minimum, level, ready } = policy
  return <details className="confidence-details">
    <summary>Matching confidence · {levels[level]}{!ready && ' · Gathering examples'}</summary>
    <div>
      <p><b>{positive} confirmed here · {negative} other choices</b> including dismissals and screenshots confirmed elsewhere.</p>
      {!ready
        ? <p>MindVault needs at least {minimum} examples in each group before changing the standard thresholds.</p>
        : <p>{level === 'standard' ? 'The standard rules performed best or tied in this check.' :
          level === 'supported' ? 'Consistent confirmations let a keyword and a similar example qualify together more often.' :
            'Past choices showed a risk of filing unrelated screenshots. This category needs stronger evidence.'}</p>}
      <p>Replaying past choices with each screenshot excluded from its own examples gives
        {' '}<b>{replay.matched} matched · {replay.missed} missed · {replay.incorrect} incorrect</b>.
        {level !== 'standard' && ' Standard rules gave ' + baseline.matched + ' matched, ' + baseline.missed + ' missed and ' + baseline.incorrect + ' incorrect.'}
        {' '}These counts describe past choices. Future results may differ.</p>
      <p>Minimum lead over the next category <b>{policy.margin.toFixed(2)}</b>.
        {policy.floor > 0 && ' Minimum score ' + policy.floor.toFixed(2) + '.'}
        {' '}A keyword with a confirmed example needs at least {policy.example_similarity.toFixed(2)} similarity.
        {' '}Scores are ranking signals. Close matches stay in review.</p>
    </div>
  </details>
}

export function CategoryForm({ api, profile, idea, inline = false, onSave, onCancel }) {
  const [name, setName] = useState(profile?.name || idea?.name || '')
  const [description, setDescription] = useState(profile?.description || '')
  const [keywords, setKeywords] = useState(profile?.keywords.join(', ') || '')
  const [automatic, setAutomatic] = useState(profile?.auto_assign ?? true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const words = [...new Set(keywords.split(',').map(word => word.trim()).filter(Boolean))]

  async function submit(event) {
    event.preventDefault()
    if (saving || !name.trim()) return
    if (words.length > 30 || words.some(term => term.length > 60)) {
      setError('Enter up to 30 keywords or phrases of up to 60 characters each.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await onSave({ name: name.trim(), description: description.trim(), keywords: words, auto_assign: automatic })
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return <form className={`category-profile${inline ? ' inline-profile' : ''}`} onSubmit={submit}>
    <h3>{profile ? `Matching rules for ${profile.name}` : 'Add a category'}</h3>
    {!profile && <label>New category name
      <input autoFocus required maxLength={80} value={name} placeholder="e.g. Gardening"
        onChange={event => setName(event.target.value)} />
    </label>}
    <label>Description (optional)
      <textarea rows={2} maxLength={500} value={description} placeholder="What belongs here? For example, growing herbs and caring for houseplants."
        onChange={event => setDescription(event.target.value)} />
    </label>
    <label>Keywords or phrases (optional)
      <input value={keywords} placeholder="e.g. pruning, cuttings, seed starting"
        onChange={event => setKeywords(event.target.value)} />
    </label>
    {idea && <div className="idea-vocabulary">
      <p>Select any shared terms that should count as keywords. Check broad terms before saving.</p>
      <div className="draft-chips">{idea.keywords.map(term => {
        const selected = words.some(word => word.toLowerCase() === term)
        return <button type="button" key={term} aria-pressed={selected} disabled={saving || (!selected && words.length >= 30)}
          onClick={() => setKeywords((selected ? words.filter(word => word.toLowerCase() !== term) : [...words, term]).join(', '))}>
          {selected ? '✓ ' : '+ '}{term}
        </button>
      })}</div>
    </div>}
    <RuleSuggestions api={api} name={name.trim()} description={description} words={words}
      setDescription={setDescription} setKeywords={setKeywords} automatic={!profile} disabled={saving} />
    <label className="category-auto">
      <input type="checkbox" checked={automatic} onChange={event => setAutomatic(event.target.checked)} />
      Automatically assign strong matches on future uploads
    </label>
    <p>MindVault checks the whole library on your Mac. Existing screenshots stay as filed until you approve a change. Uncertain matches always go to review.</p>
    <div className="category-buttons">
      <button className="primary-button" type="submit" disabled={saving || !name.trim()}>
        {saving ? 'Checking library…' : profile ? 'Save & recheck' : 'Add category'}
      </button>
      <button className="plain-button" type="button" onClick={onCancel} disabled={saving}>Cancel</button>
    </div>
    {error && <p role="alert">{error}</p>}
  </form>
}

export function VisualContext({ api, assetId, onChanged }) {
  const url = `/api/assets/${assetId}/vision`
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api(url, { cache: 'no-store' }).then(data => { if (active) setResult(data) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api, url])

  async function change(method) {
    setBusy(true)
    setError('')
    try {
      setResult(await api(url, { method }))
      onChanged()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const visual = result?.visual_context
  return <section className="visual-context" aria-label="Visual context" aria-busy={busy}>
    <strong>Visual context · Local AI</strong>
    {visual ? <>
      <p>{visual.description}</p>
      {visual.titles.length > 0 && <p><b>Possible titles</b> · {visual.titles.join(' · ')}</p>}
      {visual.topics.length > 0 && <p><b>Topics</b> · {visual.topics.join(' · ')}</p>}
      <p>Check names against the original. {visual.model} can misread posters. {result.indexed ? '' : 'Visual similarity is unavailable. Keyword matching still works.'}</p>
    </> : <p>Describe posters, diagrams and other images on your Mac.</p>}
    <p>Visual clues help suggest categories and find screenshots in Search and Ask. MindVault keeps them separate from OCR and notes. Ask can cite saved text, notes and linked goals or projects.</p>
    <div className="category-buttons">
      <button type="button" className="quiet-button" disabled={busy || (!result && !error)}
        onClick={() => change('POST')}>{busy ? 'Working on your Mac…' : visual ? 'Analyze again' : 'Analyze image'}</button>
      {visual && <button type="button" className="plain-button" disabled={busy}
        onClick={() => change('DELETE')}>Remove visual context</button>}
    </div>
    {error && <p role="alert">{error}</p>}
  </section>
}

const pageSize = 6

export default function CategoryReview({ api, scan, onOpen, onReviewed }) {
  const [report, setReport] = useState(null)
  const [open, setOpen] = useState(false)
  const [category, setCategory] = useState('')
  const [assetId, setAssetId] = useState('')
  const [editing, setEditing] = useState(false)
  const [limit, setLimit] = useState(pageSize)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [notice, setNotice] = useState(null)
  const [error, setError] = useState('')
  const sequence = useRef(0)
  const panel = useRef(null)

  useEffect(() => {
    async function load() {
      const id = ++sequence.current
      try {
        const data = await api('/api/categories/matches', { cache: 'no-store' })
        if (id === sequence.current) {
          setReport(data)
          setConfirm(false)
          setError('')
        }
      } catch (err) {
        if (id === sequence.current) setError(err.message)
      }
    }
    setConfirm(false)
    setNotice(null)
    setAssetId(scan?.assetId || '')
    if (scan?.report) {
      setReport(scan.report)
      setCategory(scan.name)
      setError('')
      setEditing(false)
      setLimit(pageSize)
      setOpen(!scan.inline)
    } else {
      load()
      if (scan?.assetId || scan?.review) {
        setCategory(scan.review || '')
        setOpen(true)
        setEditing(false)
      }
    }
    if (scan?.assetId || scan?.review || (scan?.report && !scan.inline)) panel.current?.scrollIntoView({ block: 'start' })
    const sync = () => { if (!document.hidden) load() }
    document.addEventListener('visibilitychange', sync)
    return () => {
      ++sequence.current
      document.removeEventListener('visibilitychange', sync)
    }
  }, [api, scan])

  function changeScope(value) {
    setCategory(value)
    setAssetId('')
    setLimit(pageSize)
    setEditing(false)
    setConfirm(false)
    setNotice(null)
  }

  const current = report?.profiles.find(item => item.name === category)
  const matches = (report?.matches || []).filter(item => assetId ? item.id === assetId
    : category ? item.category === category : item.primary)
  const strong = matches.filter(item => item.confidence === 'strong')
  const count = matches.length
  const scope = assetId ? 'This screenshot' : category || 'All categories'

  async function saveProfile(fields) {
    const result = await api('/api/categories', request('PUT', fields))
    ++sequence.current
    setReport(result.report)
    setEditing(false)
    setError('')
    setNotice({ text: 'Settings saved. Existing screenshots have been checked again.' })
  }

  async function run(action, choices = []) {
    setBusy(true)
    setConfirm(false)
    setError('')
    try {
      let result
      let message
      if (action === 'reanalyze') {
        result = await api('/api/categories/reanalyze', request('POST'))
        changeScope('')
        message = 'Library checked. Your assignments are unchanged.'
      } else if (action === 'undo') {
        result = await api(`/api/categories/review/${notice.batch}/undo`, request('POST'))
        message = 'Previous category choices restored.'
      } else {
        const items = choices.map(({ id, category, current }) => ({ id, category, current }))
        result = await api('/api/categories/review', request('POST', { action, items }))
        message = action === 'reject' ? 'Match dismissed.' : `${result.count} category assignment${result.count === 1 ? '' : 's'} confirmed.`
      }
      ++sequence.current
      setReport(result.report || result)
      setNotice({ text: message, batch: result.batch_id })
      if (action !== 'reanalyze') await onReviewed()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="category-review" ref={panel} aria-label="Category suggestions" aria-busy={busy}>
    <div className="category-bar">
      <button type="button" className="category-toggle" aria-expanded={open} onClick={() => setOpen(value => !value)}>
        <span aria-hidden="true">{open ? '▾' : '▸'}</span> Category suggestions
        {report && <span className="category-count">{count}</span>}
        {!open && (category || assetId) && <small>{scope}</small>}
      </button>
      <button type="button" className="link-button" disabled={busy || editing}
        onClick={() => { setOpen(true); run('reanalyze') }}>Reanalyze library</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {open && <>
      {busy && <p role="status">Checking your library…</p>}
      {notice && <div role="status" className="category-notice">
        {notice.text} {notice.batch && <button type="button" className="link-button" disabled={busy}
          onClick={() => run('undo')}>Undo</button>}
      </div>}
      {report && <>
        <div className="category-summary">
          <strong>{report.total} checked · {report.protected} protected</strong>
          <span>{strong.length} strong · {count - strong.length} possible</span>
        </div>
        <p>Reviewed screenshots and confirmed categories stay protected. Matches use text, keywords, similar examples and any local visual context.</p>
        {(!report.profiles.every(p => p.indexed) || report.indexed < report.total) &&
          <p>Some items or categories have no local embedding. Text matching still works. Reanalyze to retry missing category embeddings.</p>}
        <div className="category-buttons category-scope">
          {assetId ? <><strong>Matches for this screenshot</strong>
            <button className="quiet-button" onClick={() => changeScope('')}>View all</button></>
            : <label>Review matches for
              <select value={category} disabled={busy || editing} onChange={event => changeScope(event.target.value)}>
                <option value="">All categories · best match per screenshot</option>
                {report.profiles.map(p => <option key={p.name} value={p.name}>{p.name}</option>)}
              </select>
            </label>}
          {current && !editing && <button className="quiet-button" disabled={busy}
            onClick={() => { setEditing(true); setConfirm(false) }}>Edit matching rules</button>}
          {!editing && strong.length > 0 && !confirm &&
            <button className="primary-button" disabled={busy} onClick={() => setConfirm(true)}>
              Assign strong matches ({strong.length})
            </button>}
        </div>
        {current && !editing && <p>Automatic assignment for future uploads is <b>{current.auto_assign ? 'on' : 'off'}</b> for {category}.
          {current.origin === 'custom' && ' This is one of your custom categories.'}</p>}
        {current && !editing && <ConfidenceDetails profile={current} />}
        {!current && !assetId && <p>Choose a category to edit its matching rules and automatic assignment settings.</p>}
        {editing && current && <CategoryForm api={api} profile={current} onSave={saveProfile} onCancel={() => setEditing(false)} />}
        {confirm && <div className="category-buttons category-confirm">
          <p>Confirm all {strong.length} strong {strong.length === 1 ? 'match' : 'matches'} in {scope}, including any below this page? This can replace unconfirmed labels.</p>
          <button type="button" className="primary-button" onClick={() => run('accept_strong', strong)}>Confirm assignment</button>
          <button type="button" className="plain-button" onClick={() => setConfirm(false)}>Cancel</button>
        </div>}
        {!editing && (count ? <ul className="category-matches">
          {matches.slice(0, limit).map(item => {
            const same = item.current === item.category
            return <li key={item.id + item.category}>
              <button className="category-source" type="button" onClick={() => onOpen(item)}
                aria-label={`Open original screenshot · ${item.title}`}>
                <img loading="lazy" alt="" src={`/api/assets/${item.id}/image`} />
                <span><b>{item.title}</b><span>{item.excerpt}</span></span>
              </button>
              <div className="category-evidence">
                <strong>{!same && <>{item.current} → </>}{item.category}</strong>
                <span className={`category-strength ${item.confidence}`}>{item.confidence === 'strong' ? 'Strong' : 'Possible'}</span>
                <p>{item.reasons.join(' · ')}</p>
                {item.visual && <p><b>Local AI</b> · {item.visual}</p>}
              </div>
              <div className="category-buttons">
                <button className="quiet-button" disabled={busy || confirm} onClick={() => run('accept', [item])}>
                  {same ? 'Confirm' : 'Assign'}
                </button>
                <button className="plain-button" disabled={busy || confirm} onClick={() => run('reject', [item])}>
                  {same ? 'Move to Unsorted' : 'Dismiss'}
                </button>
              </div>
            </li>
          })}
        </ul> : <p className="category-empty">No pending matches here. Try adding keywords or confirming a related example.</p>)}
        {count > limit && !editing && <button className="link-button" onClick={() => setLimit(n => n + pageSize)}>
          Show more matches ({count - limit} remaining)
        </button>}
      </>}
    </>}
  </section>
}
