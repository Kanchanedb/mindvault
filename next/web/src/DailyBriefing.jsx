import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { useCardVisibility } from './useCardVisibility'
import { ActionControls, RecordOutcome, UseIdea } from './Actions'
import './DailyBriefing.css'

const labels = { revisit: 'Worth revisiting', goal: 'For a goal', connection: 'Possible connection' }

function save(api, id, action) {
  return api(`/api/briefing/${id}`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }),
  })
}

function FeedbackHistory({ items, onOpen, onAction, busy }) {
  return <details className="briefing-history">
    <summary>Briefing feedback and snoozes ({items.length})</summary>
    <p>These choices apply to your daily briefing. Goal feedback stays separate.</p>
    {items.map(item => <div key={item.id}>
      <button type="button" className="briefing-history-source" onClick={() => onOpen(item)}>{item.title}</button>
      {item.rating && <button type="button" disabled={busy} onClick={() => onAction(item, 'clear_rating')}>
        Undo {item.rating === 'useful' ? 'useful' : 'off topic'}
      </button>}
      {item.snoozed_until && <button type="button" disabled={busy} onClick={() => onAction(item, 'unsnooze')}>
        Undo snooze until {new Date(item.snoozed_until).toLocaleDateString()}
      </button>}
      {item.applied_at && <button type="button" disabled={busy} onClick={() => onAction(item, 'clear_applied')}>
        Undo applied
      </button>}
    </div>)}
  </details>
}

function FeedbackButtons({ item, busy, onAction }) {
  const useful = item.rating === 'useful'
  return <div className="briefing-feedback" role="group" aria-label="Briefing feedback">
    <button type="button" disabled={busy} aria-pressed={useful}
      onClick={() => onAction(item, useful ? 'clear_rating' : 'useful')}>{useful ? '✓ Useful' : 'Useful'}</button>
    <button type="button" disabled={busy} onClick={() => onAction(item, 'off_topic')}>Off topic</button>
    <button type="button" disabled={busy} onClick={() => onAction(item, 'snooze')}>Snooze 7 days</button>
    <button type="button" disabled={busy} onClick={() => onAction(item, 'applied')}>Applied</button>
  </div>
}

export function Today({ data, onShown, onOpen, onBrowse, onAction, busy, onBusyChange }) {
  const [selectedId, setSelectedId] = useState(null)
  const [optionsFor, setOptionsFor] = useState(null)
  const optionsId = useId()
  const toggle = useRef(null)
  const { reviews = [], items, history } = data
  // Keep a chosen item through a refresh, but fall back to the oldest due review
  // or first remaining idea after a snooze, completion or dismissal.
  const entries = [...reviews, ...items]
  const index = Math.max(0, entries.findIndex(entry => entry.id === selectedId))
  const item = entries[index]
  const review = index < reviews.length
  const idea = useCardVisibility(item && !review && !item.shown ? item.id : null, onShown)
  const feedback = history.length > 0 && <FeedbackHistory items={history} onOpen={onOpen} onAction={onAction} busy={busy} />

  if (!item) return <>
    <article className="briefing-card briefing-empty">
      <div>
        <h2>{data.library_count ? 'Nothing to revisit today' : 'Save your first screenshot'}</h2>
        <p>{data.library_count
          ? 'MindVault checks for connections and brings back older saves after a week.'
          : 'Choose Add screenshots to start your library. Your originals stay on this Mac.'}</p>
        {data.library_count > 0 && <button className="briefing-use" onClick={onBrowse}>Browse your library →</button>}
      </div>
      <img src="/icons/mindvault.svg" alt="" />
    </article>
    {feedback}
  </>

  const source = review ? item.sources[0] : item
  const expanded = optionsFor === item.id
  const title = review ? item.title : item.excerpt || item.title
  const reason = review
    ? [item.status === 'open' ? 'Check progress' : 'How did it go?',
      new Date(item.review_on + 'T12:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
      item.goal_name].filter(Boolean).join(' · ')
    : item.reason

  function next() {
    setOptionsFor(null)
    setSelectedId(entries[(index + 1) % entries.length].id)
  }

  return <article className="briefing-card" aria-busy={busy} onKeyDown={event => {
    if (event.key === 'Escape' && expanded && !busy) {
      setOptionsFor(null)
      toggle.current.focus()
    }
  }}>
    <div className="briefing-copy">
      <div className="briefing-label">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M2 18h20M5 21h14M6 15a6 6 0 0 1 12 0M12 2v3m-9 1 2 2m16-2-2 2M1 13h2m18 0h2" />
        </svg>
        {review ? 'Check-in due' : labels[item.kind]}
      </div>
      <div className="briefing-idea" ref={idea} aria-live="polite" aria-atomic="true">
        <h2 className={expanded ? undefined : 'briefing-excerpt'}>
          {review ? <span>{title}</span> : <button type="button" title={item.title} onClick={() => onOpen(item)}>{title}</button>}
        </h2>
        <p>{reason}</p>
        {item.related && <button type="button" className="briefing-companion" onClick={() => onOpen(item.related)}
          title={item.related.excerpt}>Compare with {item.related.title}</button>}
        {expanded && item.related && <p>{item.related.excerpt}</p>}
      </div>
      <div className="briefing-controls">
        {review ? <RecordOutcome item={item} disabled={busy} className="briefing-use" />
          : <UseIdea className="briefing-use" sources={item.related ? [item, item.related] : [item]}
            origin="briefing" goalId={item.goal_id}>Use this idea <span aria-hidden="true">→</span></UseIdea>}
        <button type="button" className="briefing-more" ref={toggle} aria-label="More options" disabled={busy}
          aria-expanded={expanded} aria-controls={optionsId}
          onClick={() => setOptionsFor(expanded ? null : item.id)}>•••</button>
        {entries.length > 1 && <button type="button" className="briefing-next" disabled={busy} onClick={next}
          aria-label={`Next briefing item, currently ${index + 1} of ${entries.length}`}>
          {index + 1} of {entries.length} <span aria-hidden="true">›</span>
        </button>}
      </div>
    </div>
    {source && <button type="button" className="briefing-source" aria-label={`Open screenshot · ${source.filename || source.title}`}
      onClick={() => onOpen(source, review ? item.goal_id : undefined)}>
      <img src={`/api/assets/${source.id}/image`} alt="" />
    </button>}
    <div id={optionsId} className="briefing-options" hidden={!expanded}>
      {expanded && (review ? <ActionControls item={item} compact onBusyChange={onBusyChange} />
        : <FeedbackButtons item={item} busy={busy} onAction={onAction} />)}
      {expanded && feedback}
    </div>
  </article>
}

export default function DailyBriefing({ api, onOpen, onBrowse, onActivity, refreshToken }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(null)
  const requestId = useRef(0)

  const reload = useCallback(async () => {
    const request = ++requestId.current
    try {
      const response = await api('/api/briefing')
      if (request === requestId.current) {
        setData(response)
        setError('')
      }
    } catch (err) {
      if (request === requestId.current) setError(err.message)
    }
  }, [api])

  useEffect(() => {
    reload()
    function sync() {
      if (document.visibilityState === 'visible') reload()
    }
    document.addEventListener('visibilitychange', sync)
    return () => {
      ++requestId.current
      document.removeEventListener('visibilitychange', sync)
    }
  }, [reload, refreshToken])

  useEffect(() => {
    if (!data?.next_day) return
    const timer = setTimeout(() => {
      if (document.visibilityState === 'visible') reload()
    }, Math.max(1000, Date.parse(data.next_day) - Date.now() + 250))
    return () => clearTimeout(timer)
  }, [data?.next_day, reload])

  async function shown(id) {
    try {
      await save(api, id, 'shown')
      setData(current => ({
        ...current,
        items: current.items.map(item => item.id === id ? { ...item, shown: true } : item),
      }))
    } catch (err) {
      setError(`Couldn't remember this visit. ${err.message}`)
    }
  }

  async function act(item, action) {
    const messages = {
      useful: ['Marked useful for future briefings.', 'clear_rating'],
      off_topic: ['Hidden from future briefings.', item.rating === 'useful' ? 'useful' : 'clear_rating'],
      snooze: ['Snoozed for 7 days.', 'unsnooze'],
      applied: ['Marked as applied and removed from reminders.', 'clear_applied'],
      clear_rating: ['Rating removed.'],
      unsnooze: ['Snooze removed.'],
      clear_applied: ['Applied mark removed.'],
    }
    setBusy(true)
    setError('')
    setNotice(null)
    try {
      await save(api, item.id, action)
      const [message, undo] = messages[action]
      setNotice({ item, message, undo })
      await reload()
      onActivity?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="daily-briefing" aria-label="Today’s briefing">
    {error && <div role="alert"><span>{error}</span>
      <button type="button" onClick={reload}>Refresh</button>
    </div>}
    {notice && <div role="status">
      <span>{notice.message}</span>
      {notice.undo && <button type="button" disabled={busy}
        onClick={() => act(notice.item, notice.undo)}>Undo</button>}
    </div>}
    {!data && !error && <p role="status">Looking through your saved screenshots…</p>}
    {data && <Today key={data.date} data={data} onOpen={onOpen} onBrowse={onBrowse}
      onShown={shown} onAction={act} busy={busy} onBusyChange={setBusy} />}
  </section>
}
