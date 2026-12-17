import { useCallback, useEffect, useRef, useState } from 'react'
import { useCardVisibility } from './useCardVisibility'
import { UseIdea } from './Actions'
import './GoalSuggestions.css'

const selectionKey = 'mindvault.home.goal'

function put(body) {
  return { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

export function TopicMatch({ match, onOpen }) {
  return <div className="topic-match">
    <span>
      <b>{{ direct: 'Direct', related: 'Related', connected: 'Connected' }[match.kind]}</b> ·{' '}
      {match.reason}{match.via && <> <button type="button" onClick={() => onOpen(match.via, match.goal?.id)}>
        {match.via.title}
      </button></>}
      {match.topic && <> · {match.topic}</>}
      {match.terms.length > 0 && <> · {match.terms.join(', ')}</>}
      {match.similarity != null && <> · Similarity {match.similarity.toFixed(3)}</>}
    </span>
  </div>
}

export function GoalFeedbackActions({ item, goal, onAction, busy = false }) {
  const useful = item.rating === 'useful'
  const offTopic = item.rating === 'off_topic'
  const applied = Boolean(item.applied_at)
  const snoozed = Boolean(item.snoozed_until)
  const elsewhere = !item.linked && item.goal_name
  return <div className="suggestion-actions" role="group" aria-label={`Feedback for ${item.title} in ${goal.name}`}>
    <span className="goal-action-context">For {goal.name}</span>
    <button type="button" className="plain-button" aria-pressed={useful} disabled={busy}
      onClick={() => onAction(item, useful ? 'clear_rating' : 'useful')}>
      {useful ? '✓ Useful' : 'Useful'}
    </button>
    <button type="button" className="plain-button off-topic-action" aria-pressed={offTopic} disabled={busy}
      onClick={() => onAction(item, offTopic ? 'clear_rating' : 'off_topic')}>
      {offTopic ? '✓ Off topic' : 'Off topic'}
    </button>
    <button type="button" className="plain-button" aria-pressed={snoozed} disabled={busy}
      onClick={() => onAction(item, snoozed ? 'unsnooze' : 'snooze')}>
      {snoozed ? `Undo snooze until ${new Date(item.snoozed_until).toLocaleDateString()}` : 'Snooze 7 days'}
    </button>
    <button type="button" className="plain-button" aria-pressed={applied} disabled={busy}
      onClick={() => onAction(item, applied ? 'clear_applied' : 'applied')}>
      {applied ? '✓ Applied' : 'Mark applied'}
    </button>
    <UseIdea sources={[item]} origin="recommendation" goalId={goal.id} />
    {elsewhere ? <span className="filed-elsewhere">Filed under {item.goal_name}</span>
      : <button className="related-link quiet-button" type="button" disabled={busy}
        onClick={() => onAction(item, item.linked ? 'unlink' : 'link')}>
        {item.linked ? 'Unlink' : 'Link to'} {goal.kind}
      </button>}
  </div>
}

function RelatedList({ data, goal, onOpen, onAction, busy, feedback }) {
  const direct = data.related.filter(item => item.kind === 'direct').length
  const connected = data.related.filter(item => item.kind === 'connected').length
  const similar = data.related.length - direct - connected
  return <>
    <details className="match-guide">
      <summary>How these matches were found</summary>
      <p>Checked {data.library_count} screenshots across your library, including those without notes and those filed elsewhere.</p>
      <ul>
        <li><b>{direct} direct</b> · You linked the screenshot or the topic appears in its text, title, tags, category, filename or note.</li>
        <li><b>{similar} related</b> · The content matches the topic or a direct source by meaning or shared words.</li>
        <li><b>{connected} connected</b> · These follow strong or corroborated links between screenshots. Open a source below to check the connection.</li>
      </ul>
      <p>Higher similarity means closer wording or meaning. A score beside a source compares those two screenshots. It isn’t a probability.</p>
      <p>For example, two shared terms in one passage and a similarity of {data.thresholds.example} or more can connect a screenshot to a direct source. Topic map links start at {data.thresholds.map}. When two distinct originals support the same source term, MindVault checks other group members for links to both or a strong match of {data.thresholds.strong} or more to one.</p>
      <p>The Suggestions tab uses your focus, feedback and timing to choose up to three items. Browsing this list does not start the reminder timer.</p>
    </details>
    {data.related.length > 0 && <p className="goal-scope">Feedback shapes suggestions for <strong>{goal.name}</strong>. All matches stay in this list. Select a marked choice again to undo it.</p>}
    {data.related.length ? <ul className="suggestions-list related-list">
      {data.related.map(item => <li key={item.id}>
        <button className="suggestion-source" type="button" onClick={() => onOpen(item, goal.id)}
          aria-label={`Open original screenshot · ${item.filename}`}>
          <img src={`/api/assets/${item.id}/image`} alt="" loading="lazy" />
          <span>
            <strong>{item.title}</strong>
            {item.filename !== item.title && <small>{item.filename}</small>}
            {item.excerpt && <span className="suggestion-quote">{item.excerpt}</span>}
          </span>
        </button>
        <TopicMatch match={item} onOpen={onOpen} />
        <GoalFeedbackActions item={item} goal={goal} onAction={onAction} busy={busy} />
        {feedback?.id === item.id && feedback.message}
      </li>)}
    </ul> : <p className="goal-hint">No related screenshots found in your library yet.</p>}
  </>
}

function SuggestionReason({ item, goal, onOpen }) {
  if (item.linked) return `You linked this screenshot to ${goal.name}.`
  const terms = item.terms.map(term => '“' + term + '”').join(', ')
  if (item.example) return <>
    {terms ? `Shares ${terms} with ` : 'Similar in meaning to '}
    <button type="button" onClick={() => onOpen(item.example, goal.id)}
      title={item.example.title}>a linked screenshot</button>
  </>
  const subject = goal.intent ? 'focus' : goal.kind
  if (terms) return `Words from your ${subject} · ${terms}`
  return `Related by meaning to your ${subject} · ${goal.intent || goal.name}`
}

function Influence({ influence, goal, onOpen }) {
  const reason = {
    useful: 'you marked useful',
    off_topic: 'you marked off topic',
    applied: 'you applied',
    worked: 'you used in an action that worked',
    didnt_work: 'you used in an action that didn’t work',
    opened: 'you opened several times',
  }[influence.signal]
  return <p className="suggestion-reason learning-reason">
    {influence.direction === 'higher' ? 'Higher' : 'Lower'} priority because it resembles{' '}
    <button type="button" onClick={() => onOpen(influence.source, goal.id)}
      title={influence.source.title}>a screenshot</button> {reason} for this {goal.kind}.
  </p>
}

function Suggestion({ item, goal, onOpen, onAction, onShown, busy }) {
  const card = useCardVisibility(item.id, onShown)

  return <li ref={card} className="goal-suggestion">
    <button className="suggestion-source" type="button" onClick={() => onOpen(item, goal.id)}
      aria-label={`Open original screenshot · ${item.title}`}>
      <img src={`/api/assets/${item.id}/image`} alt="" loading="lazy" />
      <span>
        {item.revisit && <small>Worth revisiting · Saved {item.saved_days} days ago</small>}
        <strong>{item.title}</strong>
        <span className="suggestion-quote">{item.excerpt}</span>
      </span>
    </button>
    <p className="suggestion-reason"><SuggestionReason item={item} goal={goal} onOpen={onOpen} /></p>
    {item.influence && <Influence influence={item.influence} goal={goal} onOpen={onOpen} />}
    <GoalFeedbackActions item={item} goal={goal} onAction={onAction} busy={busy} />
  </li>
}

function GoalFeed({ api, goal, librarySize, onLinked, onOpen, onActivity, refreshToken }) {
  const [data, setData] = useState(null)
  const [browsing, setBrowsing] = useState(true)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(null)
  const [loading, setLoading] = useState(true)
  const sequence = useRef(0)
  const base = `/api/goals/${goal.id}`
  const reload = useCallback(async () => {
    const request = ++sequence.current
    setLoading(true)
    setError('')
    try {
      const result = await api(`${base}/recommendations`)
      if (request === sequence.current) setData(result)
    } catch (err) {
      if (request === sequence.current) setError(err.message)
    } finally {
      if (request === sequence.current) setLoading(false)
    }
  }, [api, base])

  useEffect(() => {
    reload()
    function sync() {
      if (document.visibilityState === 'visible') reload()
    }
    document.addEventListener('visibilitychange', sync)
    return () => {
      ++sequence.current
      document.removeEventListener('visibilitychange', sync)
    }
  }, [reload, librarySize, refreshToken])

  const shown = useCallback(async id => {
    try {
      await api(`${base}/recommendations/${id}`, put({ action: 'shown' }))
    } catch (err) {
      setError(`Could not remember when you saw this. ${err.message}`)
    }
  }, [api, base])

  async function change(path, body, confirmation) {
    setBusy(true)
    setNotice(null)
    setError('')
    try {
      await api(base + path, put(body))
      setEditing(false)
      setNotice(confirmation)
      if (body.action === 'link' || body.action === 'unlink') onLinked()
      onActivity?.()
      await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function act(item, action, undoing = false) {
    const messages = {
      link: { text: `Linked to ${goal.name}.`, undo: 'unlink' },
      unlink: { text: `Removed link to ${goal.name}.`, undo: 'link' },
      useful: { text: `Marked useful. Similar suggestions get priority for this ${goal.kind}.`, undo: item.rating || 'clear_rating' },
      off_topic: { text: `Hidden from suggestions for this ${goal.kind}. Similar ideas get less priority.`, undo: item.rating || 'clear_rating' },
      clear_rating: { text: 'Feedback removed.' },
      snooze: { text: 'Snoozed for 7 days.', undo: 'unsnooze' },
      unsnooze: { text: 'Snooze removed.' },
      applied: { text: `Marked applied for ${goal.name}. This item will rest in Suggestions.`, undo: 'clear_applied' },
      clear_applied: { text: 'Applied mark removed.' },
      clear_opens: { text: `Cleared opens for this ${goal.kind}.` },
    }
    change('/recommendations/' + item.id, { action }, undoing ? { text: 'Change undone.' } : { item, ...messages[action] })
  }

  const message = notice && <div role="status" className="goal-feedback">
    <span>{notice.text}</span>
    {notice.undo && <button type="button" className="link-button" disabled={busy}
      onClick={() => act(notice.item, notice.undo, true)}>Undo</button>}
  </div>
  const inline = browsing && notice?.item && data?.related.some(item => item.id === notice.item.id)

  return <>
    {data && <div className="goal-views" role="group" aria-label="Goal results">
      <button type="button" aria-pressed={browsing} disabled={editing || busy}
        onClick={() => setBrowsing(true)}>All related ({data.related.length})</button>
      <button type="button" aria-pressed={!browsing} disabled={editing || busy}
        onClick={() => setBrowsing(false)}>Suggestions ({data.items.length})</button>
    </div>}
    {data && !browsing && (editing ? <form className="goal-focus" onSubmit={event => {
      event.preventDefault()
      change('/intent', { intent: draft }, { text: draft.trim() ? 'Focus saved.' : 'Focus cleared.' })
    }}>
      <label htmlFor="goal-intent">What do you want to accomplish? (optional)</label>
      <input id="goal-intent" autoFocus maxLength={300} value={draft} disabled={busy}
        placeholder="e.g. Ask better questions on customer calls" onChange={event => setDraft(event.target.value)} />
      <button className="primary-button" disabled={busy} type="submit">Save focus</button>
      <button className="plain-button" disabled={busy} type="button" onClick={() => setEditing(false)}>Cancel</button>
    </form> : <div className="goal-focus">
      {data.intent && <span>{data.intent}</span>}
      <button className="link-button" type="button" disabled={busy}
        onClick={() => { setDraft(data.intent); setEditing(true); setNotice(null) }}>
        {data.intent ? 'Edit focus' : '＋ Add a focus'}
      </button>
      {!data.intent && <span>Optional · Tell MindVault what you want to accomplish.</span>}
    </div>)}
    {error && <div className="goal-feedback goal-error" role="alert">
      <span>{error}</span><button type="button" className="quiet-button" onClick={reload}>Refresh</button>
    </div>}
    {!inline && message}
    {loading && !data && <p className="goal-hint" role="status">Looking for relevant screenshots…</p>}
    {data && <div aria-busy={loading}>
      {browsing ? <RelatedList data={data} goal={goal} onOpen={onOpen} onAction={act} busy={busy}
        feedback={inline && { id: notice.item.id, message }} />
        : data.items.length ? <ul className="suggestions-list">
        {data.items.map(item => <Suggestion key={item.id} item={item} goal={{ ...goal, intent: data.intent }} busy={busy || editing}
          onShown={shown} onAction={act} onOpen={onOpen} />)}
      </ul> : <p className="goal-hint">No suggestions ready for this {goal.kind}. {data.paused_until
        ? `A previous suggestion becomes eligible again on ${new Date(data.paused_until).toLocaleDateString()}.`
        : `${data.intent ? 'Try a different' : 'Add a'} focus or link an example in My library.`}</p>}
      {data.history.length > 0 && <details className="goal-history">
        <summary>Your feedback and snoozes ({data.history.length})</summary>
        <p>For {goal.name}, two or more opens can give similar ideas a small boost when there’s no rating or applied example nearby.</p>
        {data.history.map(item => <div key={item.id}>
          <button type="button" className="history-source" onClick={() => onOpen(item, goal.id)}>{item.title}</button>
          {item.rating && <button type="button" className="plain-button" disabled={busy || editing}
            onClick={() => act(item, 'clear_rating')}>Undo {item.rating === 'useful' ? 'useful' : 'off topic'}</button>}
          {item.snoozed_until && <button type="button" className="plain-button" disabled={busy || editing}
            onClick={() => act(item, 'unsnooze')}>Undo snooze until {new Date(item.snoozed_until).toLocaleDateString()}</button>}
          {item.applied_at && <button type="button" className="plain-button" disabled={busy || editing}
            onClick={() => act(item, 'clear_applied')}>Undo applied · {new Date(item.applied_at).toLocaleDateString()}</button>}
          {item.open_count >= 2 && <button type="button" className="plain-button" disabled={busy || editing}
            onClick={() => act(item, 'clear_opens')}>Clear {item.open_count} opens</button>}
        </div>)}
      </details>}
    </div>}
  </>
}

export default function GoalSuggestions({ goals, onCreateGoal, ...props }) {
  const [hasOpened, setHasOpened] = useState(false)
  const [selection, setSelection] = useState(() => {
    try {
      return localStorage.getItem(selectionKey) || ''
    } catch {
      return ''
    }
  })
  const goal = goals.find(item => item.id === selection)

  function select(value) {
    setSelection(value)
    try {
      localStorage.setItem(selectionKey, value)
    } catch {
      // Selection still works when Safari restricts browser storage.
    }
  }

  return <details className="home-disclosure goal-suggestions" onToggle={event => {
    // Wait for the first expansion, then keep any focus draft intact when folded.
    if (event.currentTarget.open) setHasOpened(true)
  }}>
    <summary>
      <svg viewBox="0 0 40 40" aria-hidden="true">
        <g fill="none" stroke="#86abea">
          <circle cx="20" cy="20" r="19" />
          <circle cx="20" cy="20" r="15" />
        </g>
        <circle cx="20" cy="20" r="11" fill="#3159c9" />
        <circle cx="35" cy="8" r="1.7" fill="#ff883e" />
        <path d="M20 13v14m-7-7h14m-12-5 10 10m0-10L15 25" stroke="#ff9954" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
      For your goal
    </summary>
    <div className="goal-panel">
      <div className="goal-heading">
        <p>Find useful screenshots for what you’re working on.</p>
        {goals.length ? <select aria-label="Choose a goal or project for suggestions" value={goal?.id || ''}
          onChange={event => select(event.target.value)}>
          <option value="">Choose a goal or project</option>
          {goals.map(item => <option key={item.id} value={item.id}>
            {item.kind === 'goal' ? 'Goal' : 'Project'} · {item.name}
          </option>)}
        </select> : <button type="button" className="quiet-button" onClick={onCreateGoal}>Create a goal</button>}
      </div>
      {hasOpened && goal && <GoalFeed key={goal.id} goal={goal} {...props} />}
    </div>
  </details>
}
