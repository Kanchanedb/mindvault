import { useEffect, useRef, useState } from 'react'
import { CategoryForm, ConfidenceDetails } from './CategoryReview'
import CategoryIdeas from './CategoryIdeas'
import './ManageCategories.css'

function write(method, fields) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(fields) }
}

export default function ManageCategories({ api, onChange, onBrowse, onReview, total, discovery, onOpen }) {
  const [data, setData] = useState(null)
  const [tab, setTab] = useState('Active')
  const archived = tab === 'Archived'
  const [action, setAction] = useState(null)
  const [name, setName] = useState('')
  const [target, setTarget] = useState('')
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const form = useRef(null)
  const generation = useRef(0)

  async function load() {
    const id = ++generation.current
    const results = await api('/api/categories/manage', { cache: 'no-store' })
    if (id === generation.current) setData(results)
  }

  useEffect(() => {
    load().catch(err => setError(err.message))
    return () => { ++generation.current }
  }, [total])

  useEffect(() => {
    const sync = () => {
      if (!document.hidden && !action && !busy) load().catch(err => setError(err.message))
    }
    document.addEventListener('visibilitychange', sync)
    return () => document.removeEventListener('visibilitychange', sync)
  }, [action, busy])

  useEffect(() => {
    if (action) form.current?.scrollIntoView({ block: 'nearest' })
  }, [action, preview])

  const items = data?.items || []
  const active = items.filter(c => !c.archived)
  const list = tab === 'Ideas' ? [] : archived ? items.filter(c => c.archived) : active
  const item = action?.item

  function start(kind, selected) {
    setAction(kind ? { kind, item: selected } : null)
    setName(selected?.name || '')
    setPreview(null)
    setTarget('')
    setError('')
    setNotice('')
  }

  async function run(path, options, message, isPreview = false) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await api(path, options)
      if (isPreview) {
        setPreview(result)
        return
      }
      setAction(null)
      setPreview(null)
      setNotice(typeof message === 'function' ? message(result) : message)
      await Promise.all([load(), onChange()])
    } catch (err) {
      setError(err.message)
      setPreview(null)
    } finally {
      setBusy(false)
    }
  }

  const manage = (category, kind, fields, message) => run(
    `/api/categories/${category.id}/manage`,
    write('POST', { expected_name: category.name, action: kind, ...fields }), message, kind === 'preview_merge')

  function save(fields) {
    const edit = action.kind === 'edit'
    return run('/api/categories', write(edit ? 'PUT' : 'POST', fields), result => {
      if (!edit && !result.created) return 'This category already exists. Its settings were kept.'
      return `${result.name} saved. Checked ${result.report.total} screenshots.`
    })
  }

  function panel() {
    if (!action) return null
    const cancel = <button type="button" className="plain-button" disabled={busy} onClick={() => start(null)}>Cancel</button>
    return <div className="manage-panel" ref={form}>
      {['edit','create'].includes(action.kind) &&
        <CategoryForm api={api} profile={item} onSave={save} onCancel={() => start(null)} />}
      {action.kind === 'rename' && <form onSubmit={event => {
        event.preventDefault()
        if (!busy) manage(item, 'rename', { new_name: name.trim() }, `Renamed ${item.name} to ${name.trim()}.`)
      }}>
        <label>Rename {item.name}
          <input autoFocus required maxLength={80} value={name} onChange={e => setName(e.target.value)} />
        </label>
        <p>All {item.filed} filed screenshots and their feedback will keep this category. The old name will still work in keyword search.</p>
        <div className="category-buttons">
          <button type="submit" className="primary-button" disabled={busy || !name.trim() || name.trim() === item.name}>Save name</button>
          {cancel}
        </div>
      </form>}
      {action.kind === 'archive' && <>
        <h3>Archive {item.name}?</h3>
        <p>Its {item.filed} filed screenshots stay in the library. New assignments and suggestions stop until you restore it.</p>
        <div className="category-buttons">
          <button className="primary-button" disabled={busy}
            onClick={() => manage(item, 'archive', {}, `${item.name} archived. Restore it from Archived.`)}>Confirm archive</button>
          {cancel}
        </div>
      </>}
      {action.kind === 'merge' && <>
        <label>Merge {item.name} into
          <select value={target} disabled={busy} onChange={e => { setTarget(e.target.value); setPreview(null) }}>
            <option value="">Choose a destination</option>
            {active.filter(c => c.id !== item.id).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        {preview && <div className="merge-summary">
          <strong>{preview.moving} {preview.moving === 1 ? 'screenshot' : 'screenshots'} will move to {preview.target}, including {preview.confirmed} confirmed {preview.confirmed === 1 ? 'choice' : 'choices'}.</strong>
          <p>{preview.target} will have {preview.filed_after} screenshots and keep its current rules. {preview.source} will become a search alias.</p>
          {preview.conflicts > 0 && <p>{preview.conflicts} overlapping decisions. Filed items take priority over dismissals. For other duplicates, the destination’s feedback wins.</p>}
          <p>You can undo the latest merge until a later edit affects it, another merge replaces it or a screenshot is deleted.</p>
        </div>}
        <div className="category-buttons">
          {preview
            ? <button className="primary-button" disabled={busy} onClick={() => manage(item, 'merge',
              { target_id: target, preview: preview.preview }, `Merged ${item.name} into ${preview.target}.`)}>Confirm merge</button>
            : <button className="primary-button" disabled={busy || !target}
              onClick={() => manage(item, 'preview_merge', { target_id: target })}>Preview merge</button>}
          {cancel}
        </div>
      </>}
      {error && <p role="alert">{error}</p>}
    </div>
  }

  return <section className="manage-categories" aria-label="Manage categories" aria-busy={busy}>
    <div className="manage-toolbar">
      <div className="category-buttons">
        {[['Active', active.length], ['Ideas', discovery.count], ['Archived', items.length - active.length]].map(([label, count]) =>
          <button key={label} aria-pressed={tab === label} disabled={busy}
            onClick={() => { start(null); setTab(label) }}>{label} ({count})</button>)}
      </div>
      <button className="primary-button" disabled={busy} onClick={() => { setTab('Active'); start('create') }}>＋ Create category</button>
    </div>
    {!data && !error && <p role="status">Loading categories…</p>}
    {notice && <p className="category-notice" role="status">{notice}</p>}
    {data?.undo && !action && <div className="category-notice">
      Last merge · {data.undo.source} → {data.undo.target}
      <button className="link-button" disabled={busy} onClick={() => run(
        `/api/categories/merges/${data.undo.id}/undo`, write('POST'), 'Merge undone. Assignments and feedback restored.')}>Undo merge</button>
    </div>}
    {error && !action && <p role="alert">{error} <button className="link-button"
      onClick={() => { setError(''); load().catch(err => setError(err.message)) }}>Refresh</button></p>}
    {action?.kind === 'create' && panel()}
    {tab === 'Ideas'
      ? <CategoryIdeas api={api} discovery={discovery} onOpen={onOpen} onChange={async () => {
          await Promise.all([load(), onChange()])
        }} onReview={onReview} />
      : data && !list.length && <p>{archived ? 'No archived categories.' : 'Create your first category to organize screenshots.'}</p>}
    {list.length > 0 && <>
      <p className="manage-guide">{archived ? 'Archived categories stay available in the library filter.' :
        'Filed includes provisional labels. Pending shows matches awaiting a decision. Choose a count to open the screenshots.'}</p>
      <div className="manage-list">
        <div className="manage-grid manage-head" aria-hidden="true"><span>Category</span><span>Filed</span>
          <span>Confirmed</span><span>Pending</span><span>Auto-file</span><span>Actions</span></div>
        {list.map(c => <article key={c.id} className="manage-row">
          <div className="manage-grid">
            <div className="manage-name"><h3>{c.name}</h3><small>{c.origin === 'starter' ? 'Starter' : c.origin === 'custom' ? 'Custom' : 'Imported'}</small>
              {c.dismissed > 0 && <small>{c.dismissed} dismissed or corrected</small>}
              {c.aliases.length > 0 && <small>Also searchable as {c.aliases.join(', ')}</small>}
            </div>
            <div><span className="manage-caption">Filed</span><button className="link-button" disabled={!c.filed}
              aria-label={`Browse ${c.filed} screenshots in ${c.name}`} onClick={() => onBrowse(c.name)}>{c.filed}</button></div>
            <div><span className="manage-caption">Confirmed</span><span className="manage-num">{c.confirmed}</span></div>
            <div><span className="manage-caption">Pending</span><button className="link-button" disabled={archived}
              aria-label={`Review ${c.pending} matches for ${c.name}`} onClick={() => onReview(c.name)}>{c.pending}</button>
              {c.strong > 0 && <small className="strong-count">{c.strong} strong</small>}</div>
            <div><span className="manage-caption">Auto-file</span>
              <button className="auto-switch" role="switch" aria-checked={c.auto_assign} aria-label={`Auto-file ${c.name}`}
                disabled={busy || archived || !!action} onClick={() => run('/api/categories', write('PUT',
                  { name: c.name, auto_assign: !c.auto_assign }),
                  `Automatic filing ${c.auto_assign ? 'off' : 'on'} for ${c.name}. Existing assignments are unchanged.`)}>
                {c.auto_assign ? 'On' : 'Off'}</button>
            </div>
            <div className="manage-actions">
              {archived ? <button disabled={busy} onClick={() => manage(c, 'restore', {}, `${c.name} restored to Active.`)}>Restore</button>
                : ['Edit', 'Rename', 'Merge', 'Archive'].map(label => <button key={label}
                  disabled={busy || (label === 'Merge' && active.length < 2)} onClick={() => start(label.toLowerCase(), c)}>{label}</button>)}
            </div>
          </div>
          {!archived && <ConfidenceDetails profile={c} />}
          {item?.id === c.id && panel()}
        </article>)}
      </div>
    </>}
  </section>
}
