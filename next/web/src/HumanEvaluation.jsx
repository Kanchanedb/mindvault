import { useEffect, useRef, useState } from 'react'
import './HumanEvaluation.css'

function WriteQuery({ state, busy, submit }) {
  const [query, setQuery] = useState('')
  function save(event) {
    event.preventDefault()
    if (query.trim()) submit('queries', { query: query.trim() })
  }
  return <form onSubmit={save} autoComplete="off">
    <h2><label htmlFor="pilot-search">What would you type to find a screenshot you remember?</label></h2>
    <p>Write {state.required} different searches in your own words, one at a time. Think of something you know you saved for each search.
      Work from memory without browsing, trying a search or asking AI for help.</p>
    <input type="text" id="pilot-search" value={query} maxLength={500} required disabled={busy}
      autoComplete="off" spellCheck={false} autoCorrect="off" autoCapitalize="off" autoFocus={state.written > 0}
      onChange={event => setQuery(event.target.value)} />
    <div className="pilot-actions">
      <span>Once saved, your wording is final.</span>
      <button className="primary-button" disabled={busy || !query.trim()}>{busy ? 'Saving…' : 'Save search'}</button>
    </div>
    <p>After all {state.required} searches, you’ll pick the screenshots you had in mind. Rankings stay hidden until you finish.</p>
  </form>
}

const imagePath = id => '/api/assets/' + encodeURIComponent(id) + '/image'

// Deliberately separate from the Library preview, which records activity and shows metadata.
function Original({ id, number, close }) {
  const dialog = useRef(null)
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])
  return <dialog className="screenshot-dialog" ref={dialog} onClose={close} aria-labelledby="pilot-preview">
    <div className="screenshot-preview-header">
      <h2 id="pilot-preview">Original {number}</h2>
      <button className="quiet-button" onClick={() => dialog.current.close()}>Close</button>
    </div>
    <div className="screenshot-preview-stage" tabIndex={0}>
      <img src={imagePath(id)} alt={'Original screenshot ' + number} />
    </div>
  </dialog>
}

function ChooseOriginals({ state, busy, submit }) {
  const [selected, setSelected] = useState([])
  const [preview, setPreview] = useState(null)
  function saveMissing() {
    if (window.confirm('Save without a match? This counts as a miss for both rankings and cannot be changed.')) {
      submit('targets', { target_ids: [] })
    }
  }
  return <>
    <h2>Which screenshots did you mean?</h2>
    <blockquote translate="no">{state.query}</blockquote>
    <p>Check every original that would satisfy this search. Tap an image to enlarge it. The order is independent of your search.</p>
    <div className="pilot-grid" role="group" aria-label="Unranked originals">
      {state.original_ids.map((id, index) => <div key={id}>
        <button onClick={() => setPreview(index)} aria-label={'Enlarge original ' + (index + 1)}>
          <img src={imagePath(id)} loading="lazy" alt={'Original ' + (index + 1)} />
        </button>
        <label>
          <input type="checkbox" disabled={busy} checked={selected.includes(id)}
            onChange={event => setSelected(event.target.checked ? [...selected, id] : selected.filter(item => item !== id))} />
          Original {index + 1}
        </label>
      </div>)}
    </div>
    <div className="pilot-actions">
      <span role="status">{selected.length} selected · Saved choices are final.</span>
      {!selected.length && <button className="plain-button" disabled={busy} onClick={saveMissing}>I can’t identify it</button>}
      <button className="primary-button" disabled={busy || !selected.length}
        onClick={() => submit('targets', { target_ids: selected })}>{busy ? 'Saving…' : 'Save selection'}</button>
    </div>
    {preview !== null && <Original id={state.original_ids[preview]} number={preview + 1} close={() => setPreview(null)} />}
  </>
}

function Comparison({ title, metrics, total, overlap = false }) {
  const rows = overlap ? [
    ['Both', m => m.both], ['Library only', m => m.library_only],
    ['Ask only', m => m.ask_only], ['Neither', m => m.neither],
  ] : [
    ['First result', m => m.hit_at_1 + '/' + total], ['Top five', m => m.hit_at_5 + '/' + total],
    ['MRR@5', m => m.mrr_at_5.toFixed(4)],
  ]
  return <div>
    <table>
      <caption>{title}</caption>
      <thead><tr><th scope="col">{overlap ? 'Found by' : 'Measure'}</th><th scope="col">Previous</th><th scope="col">Current</th></tr></thead>
      <tbody>{rows.map(([name, read]) => <tr key={name}>
        <th scope="row">{name}</th><td>{read(metrics.before)}</td><td>{read(metrics.after)}</td>
      </tr>)}</tbody>
    </table>
    {!overlap && <p>{metrics.improved} improved · {metrics.tied} tied · {metrics.regressed} regressed</p>}
  </div>
}

export function EvaluationStage({ state, busy, submit }) {
  const { status, written, labeled, required } = state
  return <div className="pilot-panel">
    <div className="pilot-progress" role="status">
      {status === 'writing' && <span>1 · Write searches · {written} of {required} saved</span>}
      {status === 'labeling' && <span>2 · Match originals · {labeled} of {required} saved</span>}
      {status === 'changed' && <span>2 · Match originals · Library changed</span>}
      {status === 'locked' && <span>3 · Compare rankings · {required} searches locked</span>}
      {status === 'complete' && <span>Complete · {required} searches · {state.library_size} screenshots</span>}
      <progress value={written + labeled} max={required * 2} aria-label="Saved searches and selections" />
    </div>
    {status === 'writing' && <WriteQuery state={state} busy={busy} submit={submit} />}
    {status === 'labeling' && <ChooseOriginals state={state} busy={busy} submit={submit} />}
    {status === 'changed' && <>
      <h2>Your library changed</h2>
      <p>The comparison needs the same library for every search. Keep your {written} searches and
        clear your {labeled} saved selections to match them again against the current originals.</p>
      <button className="quiet-button" disabled={busy} onClick={() => {
        if (window.confirm('Clear all saved selections and restart labeling? Your searches will stay locked.')) submit('relabel')
      }}>Restart labeling</button>
    </>}
    {status === 'locked' && <>
      <h2>Ready to compare rankings</h2>
      <p>MindVault will run the previous and current rankings on the same searches and screenshots.
        This checks which images Library and Ask retrieve. It won’t generate answers.</p>
      <button className="primary-button" disabled={busy} onClick={() => submit('score')}>
        {busy ? 'Comparing locally…' : 'Compare rankings'}
      </button>
    </>}
    {status === 'complete' && <>
      <h2>How often did your screenshots turn up?</h2>
      <p>Each search counts once, using its first matching screenshot. Searches without an identified original
        ({state.unidentified} of {required}) count as misses for both versions.</p>
      <div className="pilot-comparisons">
        <Comparison title="Library search" metrics={state.results.library} total={required} />
        <Comparison title="Ask retrieval" metrics={state.results.ask} total={required} />
        <Comparison title="Top five overlap" metrics={state.results.overlap} overlap />
      </div>
      <p>MRR@5 averages the reciprocal of the first matching position, with zero for a miss in the top five.
        Higher is better. This pilot measures retrieval for your searches only.</p>
    </>}
  </div>
}

export default function HumanEvaluation({ api }) {
  const [state, setState] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const alert = useRef(null)
  useEffect(() => {
    const controller = new AbortController()
    api('/api/evaluation', { cache: 'no-store', signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setState(data) })
      .catch(problem => { if (!controller.signal.aborted) setError(problem.message) })
    return () => controller.abort()
  }, [api])

  useEffect(() => {
    // Let autofocus keep the next search above the on-screen keyboard.
    if (state?.status !== 'writing' || !state.written) window.scrollTo(0, 0)
  }, [state])
  useEffect(() => { alert.current?.scrollIntoView({ block: 'nearest' }) }, [error])

  async function submit(action, data = {}) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      setState(await api('/api/evaluation/' + action, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revision: state.revision, ...data }),
      }))
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }

  return <section className="human-pilot" aria-label="Search evaluation">
    {!state && !error && <p role="status">Loading saved progress…</p>}
    {state && <EvaluationStage key={state.revision} state={state} busy={busy} submit={submit} />}
    {error && <div ref={alert} role="alert">{error} <button className="quiet-button" onClick={() => window.location.reload()}>Reload saved progress</button></div>}
    <p className="pilot-note">Searches, selections and results stay on this Mac.
      {state && state.status !== 'complete' && ' You can return after any save. Keep your library unchanged until the comparison is complete.'}</p>
  </section>
}
