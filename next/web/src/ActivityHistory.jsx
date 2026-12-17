import { useEffect, useRef, useState } from 'react'
import './ActivityHistory.css'

const labels = {
  useful: 'Useful', off_topic: 'Off topic', clear_rating: 'Rating cleared',
  snooze: 'Snoozed', unsnooze: 'Snooze removed', applied: 'Applied',
  clear_applied: 'Applied removed', link: 'Linked', unlink: 'Unlinked',
}
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export default function ActivityHistory({ api, onChange, onOpen, refreshToken }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState('')
  const [notice, setNotice] = useState('')
  const [reload, setReload] = useState(0)
  const [expanded, setExpanded] = useState(false)
  const latest = useRef(0)

  useEffect(() => {
    const request = ++latest.current
    const controller = new AbortController()
    async function load() {
      try {
        const result = await api('/api/activity', { signal: controller.signal, cache: 'no-store' })
        if (!controller.signal.aborted && request === latest.current) {
          setData(result)
          setError('')
        }
      } catch (err) {
        if (!controller.signal.aborted && request === latest.current) setError(err.message)
      }
    }
    const sync = () => { if (!document.hidden) setReload(n => n + 1) }
    document.addEventListener('visibilitychange', sync)
    load()
    return () => {
      controller.abort()
      document.removeEventListener('visibilitychange', sync)
    }
  }, [api, reload, refreshToken])

  async function change(action) {
    ++latest.current
    setBusy(true)
    setNotice('')
    setError('')
    try {
      const result = await api('/api/activity', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }),
      })
      ++latest.current
      setData(result)
      setConfirm('')
      setNotice({
        pause: 'Open history paused on both devices.',
        resume: 'New opens will be counted again.',
        clear_opens: 'Open counts and dates cleared across all goals.',
        clear_log: 'Feedback log cleared. Your current choices are unchanged.',
      }[action])
      onChange()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="activity-history analytics-panel" aria-labelledby="activity-heading">
    <h2 id="activity-heading">Activity on this Mac</h2>
    {error && <p role="alert">{error} <button className="link-button" onClick={() => setReload(n => n + 1)}>Retry</button></p>}
    {data && <>
      <div className="activity-controls">
        <div>
          <strong>{data.opens} original {data.opens === 1 ? 'open' : 'opens'} · {data.remember_opens ? 'History on' : 'History paused'}</strong>
          <p>MindVault stores how often and when you last opened each screenshot. Repeat opens can influence suggestions. Ratings carry more weight.</p>
        </div>
        <button type="button" className="quiet-button" disabled={busy}
          onClick={() => change(data.remember_opens ? 'pause' : 'resume')}>
          {data.remember_opens ? 'Pause open history' : 'Resume open history'}
        </button>
        {data.opens > 0 && <button className="plain-button" disabled={busy} onClick={() => setConfirm('clear_opens')}>Clear opens</button>}
      </div>
      <details open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
        <summary>Recent feedback</summary>
        {data.recent.length ? <>
          <p>Latest 20 feedback actions across goals and your daily briefing. Select a title to open the original.</p>
          <ol>{data.recent.map(entry => <li key={entry.id}>
            <div><strong>{labels[entry.action]}</strong> · {entry.goal || 'Daily briefing'}
              <button className="link-button" onClick={() => onOpen({id: entry.screenshot_id, title: entry.title})}>{entry.title}</button>
            </div>
            <time dateTime={entry.created_at}>{dateTime.format(new Date(entry.created_at))}</time>
          </li>)}</ol>
          <button className="plain-button" disabled={busy} onClick={() => setConfirm('clear_log')}>Clear feedback log</button>
        </> : <p>No feedback logged yet. Try Useful or Off topic on Home.</p>}
      </details>
      {confirm && <div className="activity-controls activity-confirm" role="group" aria-label="Confirm clearing activity">
        <p>{confirm === 'clear_opens'
          ? 'Clear all open counts and dates, including goal history? Ratings, links and reminder timers will stay in place.'
          : 'Clear the entire feedback log? Your ratings, applied marks, links and snoozes will stay in place.'} This cannot be undone.</p>
        <button type="button" className="quiet-button" disabled={busy} onClick={() => setConfirm('')}>Cancel</button>
        <button type="button" className="danger-button" disabled={busy} onClick={() => change(confirm)}>Confirm clear</button>
      </div>}
      {notice && <p role="status">{notice}</p>}
    </>}
  </section>
}
