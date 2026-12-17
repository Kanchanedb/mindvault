import { useEffect, useState } from 'react'
import './LibraryAnalytics.css'
import { origins } from './Actions'

const numbers = new Intl.NumberFormat()
const percent = new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 1 })

function Metric({ label, value }) {
  return <div><dt>{label}</dt><dd>{numbers.format(value)}</dd></div>
}

function Bar({ value, total }) {
  return <span className="analytics-track" aria-hidden="true">
    <span style={{ width: total ? `${100 * value / total}%` : '0%' }} />
  </span>
}

function KnowledgeImpact({ impact }) {
  const [group, setGroup] = useState('goals')
  const counts = impact.totals
  return <section className="analytics-panel knowledge-impact" aria-labelledby="impact-title">
    <div className="analytics-line">
      <h2 id="impact-title">Knowledge impact</h2>
      <a href="#actions">View actions →</a>
    </div>
    {!counts.created ? <p>Create an action from a screenshot or answer to track what you try and how it works out.</p> : <>
      <dl className="impact-counts">
        <Metric label="Actions created" value={counts.created} />
        <Metric label="Done" value={counts.done} />
        <Metric label="Outcomes recorded" value={counts.reviewed} />
        <Metric label="Screenshots used" value={counts.sources_used} />
      </dl>
      <p>{counts.in_progress} in progress · {counts.pending_review} done and awaiting review · {counts.due} due for review · {counts.cancelled} cancelled</p>
      <p>Each completed use counts once. Screenshots used counts distinct sources of done actions. Quick Applied marks stay separate.</p>
      <div className="analytics-line impact-breakdown">
        <h3>{counts.reviewed ? counts.worked + ' of ' + counts.reviewed + ' reviewed actions worked' : 'No outcomes recorded yet'}</h3>
        <select aria-label="Group knowledge impact" value={group} onChange={e => setGroup(e.target.value)}>
          <option value="goals">By goal or project</option>
          <option value="categories">By source category</option>
          <option value="origins">By starting point</option>
          <option value="months">By review month</option>
        </select>
      </div>
      {counts.reviewed > 0 && <>
        <div className="impact-bar" aria-hidden="true">
          {['worked', 'partial', 'didnt_work'].map(key => <span key={key} style={{ flex: counts[key] }} />)}
        </div>
        <p>{counts.worked} worked · {counts.partial} partially worked · {counts.didnt_work} didn’t work</p>
      </>}
      {impact[group].map(row => <div className="impact-line" key={(row.kind || '') + row.name}>
        <strong>{group === 'origins' ? origins[row.name] : row.name ? (row.kind === 'project' ? 'Project · ' : '') + row.name : 'No linked goal'}</strong>
        <span>{group !== 'months' && row.done + ' of ' + row.created + ' done · '}
          {row.reviewed ? row.worked + ' worked · ' + row.partial + ' partial · ' + row.didnt_work + ' didn’t work' : 'No outcomes yet'}</span>
      </div>)}
      {group === 'categories' && <p>Each action appears once in each current source category. Totals can overlap.</p>}
      {group === 'months' && <p>Up to six recent months with results, by latest review date in UTC.</p>}
    </>}
  </section>
}

function Coverage({ summary }) {
  const { total, with_text, indexed, reviewed, unlinked, without_notes } = summary
  return <section className="analytics-panel">
    <h2>Library coverage</h2>
    <p>Share of all saved screenshots</p>
    <ul className="analytics-list">
      {[
        ['Text available', with_text],
        ['Indexed for semantic search', indexed],
        ['Reviewed by you', reviewed],
      ].map(([label, count]) => <li key={label}>
        <div className="analytics-line">
          <span>{label}</span>
          <strong>{numbers.format(count)} · {percent.format(count / total)}</strong>
        </div>
        <Bar value={count} total={total} />
      </li>)}
    </ul>
    <dl className="analytics-context">
      <Metric label="Without a goal or project" value={unlinked} />
      <Metric label="Without a note" value={without_notes} />
    </dl>
    <p>Links and notes are optional. A screenshot can count in both groups.</p>
  </section>
}

function CategoryStats({ counts, total, onBrowse }) {
  const { assigned, protected: kept, accepted, rejected } = counts
  const decisions = accepted + rejected
  return <section className="analytics-panel">
    <h2>Category coverage</h2>
    <p>{numbers.format(assigned)} of {numbers.format(total)} filed · {percent.format(assigned / total)}</p>
    <Bar value={assigned} total={total} />
    <dl className="analytics-context">
      <Metric label="Choices protected" value={kept} />
      <Metric label="Unsorted" value={total - assigned} />
      <Metric label="Accepted" value={accepted} />
      <Metric label="Dismissed or corrected" value={rejected} />
    </dl>
    <p>{decisions
      ? `${percent.format(accepted / decisions)} accepted across ${decisions} category decisions. Each screenshot and category pair counts once.`
      : 'Review suggestions in My library to measure how often the matches help.'}</p>
    {total > assigned && <button className="link-button" onClick={() => onBrowse({ category: 'Unsorted' })}>View unsorted screenshots →</button>}
  </section>
}

function FeedbackGroup({ title, counts }) {
  const { useful_shown, rated_shown, shown, useful, off_topic, snoozed } = counts
  return <div className="analytics-feedback">
    <div className="analytics-line">
      <h3>{title}</h3>
      {rated_shown > 0 && <strong>{percent.format(useful_shown / rated_shown)} useful</strong>}
    </div>
    <p>{numbers.format(shown)} shown · {rated_shown
      ? `${numbers.format(useful_shown)} useful out of ${numbers.format(rated_shown)} rated`
      : 'No ratings on shown items yet'}</p>
    <dl className="analytics-tally">
      <Metric label="Useful" value={useful} />
      <Metric label="Off topic" value={off_topic} />
      <Metric label="Snoozed now" value={snoozed} />
    </dl>
  </div>
}

function Feedback({ feedback }) {
  return <section className="analytics-panel">
    <h2>Recommendation feedback</h2>
    <p>Totals include All related. Percentages use only recommendations you saw and rated.</p>
    <FeedbackGroup title="Goal suggestions" counts={feedback.goals} />
    <FeedbackGroup title="Daily briefing" counts={feedback.briefing} />
    <details>
      <summary>How feedback is counted</summary>
      <p>Each screenshot counts once per goal or project and once across daily briefings. Repeated views keep the same count.</p>
      <p>Totals include current ratings from All related, even if a screenshot has never appeared in Suggestions. The percentage uses only items that have been shown and have a rating.</p>
    </details>
  </section>
}

function Breakdown({ goals, categories, total, onBrowse }) {
  const byGoal = Boolean(goals)
  const entries = goals || categories
  const focused = goals?.filter(goal => goal.has_focus).length
  const goalCount = goals?.filter(goal => goal.kind === 'goal').length
  const projectCount = goals?.filter(goal => goal.kind === 'project').length
  const categoryCount = categories?.filter(category => category.name !== 'Unsorted').length
  return <section className="analytics-panel">
    <h2>{byGoal ? 'Goals and projects' : 'Categories'}</h2>
    {entries.length > 0 ? <>
      <p>{byGoal
        ? `${goalCount} ${goalCount === 1 ? 'goal' : 'goals'} · ${projectCount} ${projectCount === 1 ? 'project' : 'projects'} · ${focused} with a focus`
        : `${categoryCount} ${categoryCount === 1 ? 'category' : 'categories'} in use. Select a category to see its screenshots.`}</p>
      <ul className="analytics-list">
        {entries.map(entry => <li key={entry.id || entry.name}>
          <button type="button" className={entry.kind || 'category'}
            aria-label={`View ${entry.kind || 'category'} · ${entry.name} · ${entry.count} ${entry.count === 1 ? 'screenshot' : 'screenshots'}`}
            onClick={() => onBrowse(byGoal ? { goalId: entry.id } : { category: entry.name })}>
            <span className="analytics-line">
              <span>
                {byGoal && <span className="analytics-kind">{entry.kind}</span>}
                {entry.name}
              </span>
              <strong>{numbers.format(entry.count)} <span aria-hidden="true">→</span></strong>
            </span>
            <Bar value={entry.count} total={total} />
          </button>
        </li>)}
      </ul>
      {byGoal && <p>Counts reflect saved links. Select a name to see the linked screenshots.</p>}
    </> : <p>{byGoal ? 'Create a goal or project in My library to track linked screenshots.' : 'No categories in use yet.'}</p>}
  </section>
}

export default function LibraryAnalytics({ api, onBrowse, librarySize, refreshToken }) {
  const [report, setReport] = useState(null)
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setLoading(true)
    setError('')
    api('/api/analytics', { signal, cache: 'no-store' })
      .then(data => { if (!signal.aborted) setReport(data) })
      .catch(err => { if (!signal.aborted) setError(err.message) })
      .finally(() => { if (!signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [api, librarySize, refreshToken, refresh])

  useEffect(() => {
    const resume = () => { if (document.visibilityState === 'visible') setRefresh(n => n + 1) }
    document.addEventListener('visibilitychange', resume)
    return () => document.removeEventListener('visibilitychange', resume)
  }, [])

  const summary = report?.summary
  return <div className="library-analytics" aria-busy={loading}>
    <div className="analytics-line analytics-header">
      <p>Across your whole library · Calculated on your Mac</p>
      <button type="button" className="quiet-button" disabled={loading} onClick={() => setRefresh(n => n + 1)}>
        {loading ? 'Refreshing…' : error ? 'Try again' : 'Refresh'}
      </button>
    </div>
    {error && <p role="alert">Couldn’t update library analytics. {error}</p>}
    {summary && !error && <>
      <dl className="analytics-overview">
        <Metric label="Screenshots saved" value={summary.total} />
        <Metric label="Added in past 7 days" value={summary.added_last_7_days} />
        <Metric label="Opened" value={summary.opened} />
        <Metric label="Marked applied" value={summary.applied} />
      </dl>
      {summary.total > 0
        ? <p>Each screenshot counts once under Opened and once under Marked applied, even after repeated use.</p>
        : <div className="analytics-panel">
            <h2>No screenshots saved yet</h2>
            <p>Use Add screenshots to get started. Your library coverage and feedback will appear here.</p>
          </div>}
      {report.impact && <KnowledgeImpact impact={report.impact} />}
      <div className="analytics-grid">
        {summary.total > 0 && <>
          <Coverage summary={summary} />
          {report.categorization && <CategoryStats counts={report.categorization} total={summary.total} onBrowse={onBrowse} />}
          <Feedback feedback={report.feedback} />
          <Breakdown categories={report.categories} total={summary.total} onBrowse={onBrowse} />
        </>}
        {(summary.total > 0 || report.goals.length > 0) &&
          <Breakdown goals={report.goals} total={summary.total} onBrowse={onBrowse} />}
      </div>
    </>}
  </div>
}
