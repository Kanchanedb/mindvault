import { useEffect, useId, useRef, useState } from 'react'
import LibraryMap from './LibraryMap'
import TopicCards from './TopicCards'
import GoalSuggestions, { GoalFeedbackActions, TopicMatch } from './GoalSuggestions'
import DailyBriefing from './DailyBriefing'
import LibraryAnalytics from './LibraryAnalytics'
import CategoryReview, { CategoryForm, VisualContext } from './CategoryReview'
import { PossibleImages, VisualMatch } from './VisualMatch'
import ManageCategories from './ManageCategories'
import { useCategoryIdeas } from './CategoryIdeas'
import ProductEvolution from './ProductEvolution'
import HumanEvaluation from './HumanEvaluation'
import ActivityHistory from './ActivityHistory'
import { ActionProvider, ActionsPage, UseIdea } from './Actions'
import homeIcon from './icons/home.svg'
import libraryIcon from './icons/library.svg'
import askIcon from './icons/ask.svg'
import actionsIcon from './icons/actions.svg'
import analyticsIcon from './icons/analytics.svg'

const navigation = [
  { page: 'home', label: 'Home', icon: homeIcon },
  { page: 'library', label: 'My library', icon: libraryIcon },
  { page: 'ask', label: 'Ask your library', icon: askIcon },
  { page: 'actions', label: 'Actions', icon: actionsIcon },
  { page: 'analytics', label: 'Analytics', icon: analyticsIcon },
]

function libraryRoute() {
  const [page, topicId] = window.location.hash.slice(1).split('/')
  const view = ['library', 'map', 'categories', 'ask', 'actions', 'analytics', 'evolution', 'evaluation'].includes(page) ? page : 'home'
  return { view, topicId: view === 'map' ? topicId || null : null }
}

const api = async (url, options) => {
  const response = await fetch(url, options)
  const payload = await response.json()
  if (response.status === 401 && !url.startsWith('/api/auth/')) window.dispatchEvent(new Event('mindvault-auth-required'))
  if (!response.ok) {
    const detail = Array.isArray(payload.detail) ? payload.detail.map(item => item.msg).join(' ') : payload.detail
    throw new Error(detail || payload.error || 'MindVault could not complete that action.')
  }
  return payload
}

function sourcesCitedByAnswer(answer, sources = []) {
  const citedNumbers = new Set([...String(answer ?? '').matchAll(/\[(\d+)\]/g)].map((match) => Number(match[1])))
  return sources.map((source, index) => ({ ...source, citation_number: Number(source.citation_number ?? index + 1) }))
    .filter(source => citedNumbers.has(source.citation_number))
}

async function askLibrary(question, signal) {
  const result = await api('/api/chat', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }), signal,
  })
  return { ...result, sources: sourcesCitedByAnswer(result.answer, result.sources) }
}

function titleFromText(text, filename) {
  const titleLine = text.split(/\r?\n/)
    .map(line => line.replace(/\s+/g, ' ').trim())
    .find(line => (line.match(/[a-z]/gi) || []).length >= 12 && line.split(' ').length >= 3)
  if (titleLine) return titleLine.length > 76 ? `${titleLine.slice(0, 73).trimEnd()}…` : titleLine
  return /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}\.(png|jpe?g|webp)$/i.test(filename)
    ? 'Untitled screenshot'
    : filename
}

function excerptFromText(text, title) {
  const excerpt = text.replace(title, '').replace(/\s+/g, ' ').trim()
  if (!excerpt) return 'No text detected. This image is still saved and available in your library.'
  return excerpt.length > 190 ? `${excerpt.slice(0, 187).trimEnd()}…` : excerpt
}

function reviewStatus(status) {
  if (status === 'confirmed') return { label: 'Reviewed by you', description: 'You saved this screenshot from the review editor.' }
  if (status === 'category_confirmed') return { label: 'Category confirmed', description: 'You chose this category. You can still review the text.' }
  if (status === 'suggested') return { label: 'Check category', description: 'MindVault proposed this label. Keep it or choose another.' }
  return { label: 'Needs a category', description: 'Check category suggestions, pick a category or leave this screenshot Unsorted.' }
}

function ScreenshotPreview({ id, title, caption, goalId, onClose }) {
  const ref = useRef(null)
  const stageRef = useRef(null)
  const counted = useRef(false)
  const [warning, setWarning] = useState('')
  const titleId = useId()
  function recordOpen() {
    // Count a successfully loaded original once per deliberate preview.
    if (counted.current) return
    counted.current = true
    api(`/api/assets/${id}/opened`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ goal_id: goalId || null }),
    }).catch(() => setWarning('This open could not be recorded locally.'))
  }
  useEffect(() => {
    if (!ref.current.open) {
      ref.current.showModal()
      stageRef.current.focus({ preventScroll: true })
    }
  }, [])
  return <dialog ref={ref} className="screenshot-dialog" aria-labelledby={titleId}
    onClose={onClose} onClick={event => { if (event.target === ref.current) ref.current.close() }}>
    <header className="screenshot-preview-header">
      <div>
        <h2 id={titleId} title={title}>{title}</h2>
        <p className="preview-caption" title={caption}>{caption}</p>
        {warning && <p role="status">{warning}</p>}
      </div>
      <button className="quiet-button" type="button" aria-label="Close preview" onClick={() => ref.current.close()}>Close</button>
    </header>
    <div ref={stageRef} className="screenshot-preview-stage" tabIndex={0} role="region" aria-label="Screenshot viewer">
      <img src={`/api/assets/${id}/image`} onLoad={recordOpen}
        onError={() => setWarning('The original could not be loaded. Try reopening the screenshot.')}
        alt={`Original screenshot: ${title}`} />
    </div>
  </dialog>
}

function ScreenshotCitation({ source, index }) {
  const [open, setOpen] = useState(false)
  const citationNumber = source.citation_number ?? index + 1

  return <>
    <article className="citation">
      <button className="citation-open" type="button" onClick={() => setOpen(true)} aria-label={`Open screenshot source ${citationNumber}: ${source.title || source.original_name}`}>
        <img src={`/api/assets/${source.id}/image`} alt="" loading="lazy" />
        <span><strong>[{citationNumber}] {source.title || source.original_name}</strong><span>{source.excerpt}</span></span>
      </button>
      {source.why_saved && <span className="citation-note"><b>Your note · separate from OCR:</b> {source.why_saved}</span>}
      {source.goal_name && <span className="citation-note"><b>Linked {source.goal_kind || 'goal/project'}:</b> {source.goal_name}</span>}
    </article>
    {open && <ScreenshotPreview id={source.id} title={source.title || source.original_name}
      caption="Source screenshot · excerpt shown in the answer" onClose={() => setOpen(false)} />}
  </>
}

export function ReplyDetails({ reply, question, onBrowse, onOpen }) {
  const { library_search: search, sources, answer, visual_matches } = reply
  if (search) return <button type="button" className="quiet-button" onClick={() => onBrowse(search.query)}>
    {search.count === 1 ? 'View in My library' : `View all ${search.count} in My library`} →
  </button>
  if (!sources.length) return <PossibleImages matches={visual_matches} onOpen={onOpen} />
  return <>
    <UseIdea origin="answer" sources={sources} question={question} answer={answer}>Use this answer</UseIdea>
    <div className="citation-list">{sources.map((source, i) => <ScreenshotCitation key={source.id} source={source} index={i} />)}</div>
  </>
}

function MatchIndicator({ asset }) {
  const exact = asset.match_type === 'exact'
  const keyword = asset.match_type === 'keyword'
  const score = Math.max(0, Math.min(1, Number(keyword ? asset.keyword_score : asset.semantic_score) || 0))
  const fill = exact ? 100 : keyword ? Math.round(Math.min(1, score * 8) * 100) : Math.round(Math.max(0, Math.min(1, (score - 0.45) / 0.25)) * 100)
  const label = exact ? 'Exact text match' : keyword ? 'Keyword match' : score >= 0.62 ? 'Strong semantic match' : score >= 0.54 ? 'Good semantic match' : 'Close semantic match'
  return <div className={`match-indicator ${exact ? 'exact' : ''}`} aria-label={label}>
    <div className="match-indicator-heading"><span>{label}</span><span>{exact ? 'Exact' : keyword ? 'Keyword' : 'Similar'}</span></div>
    <div className="match-meter" role="img" aria-label={`${label}; visual scale from weaker to stronger`}><span style={{ width: `${fill}%` }} /></div>
    <div className="match-meter-legend"><span>Weaker</span><span>Stronger</span></div>
  </div>
}

export function AssetCard({ asset, categories, goals, showMatchIndicator = false, onOpenSource, onTopicAction, selectedGoalId, onCreateCategory, onCreateGoal, onSave, onDelete, onRetryOcr, onRetryEmbedding, onVisionChanged }) {
  const initialTitle = asset.title?.trim() || titleFromText(asset.extracted_text || '', asset.original_name)
  const [title, setTitle] = useState(initialTitle)
  const [text, setText] = useState(asset.extracted_text || '')
  const [category, setCategory] = useState(asset.category || 'Unsorted')
  const [tags, setTags] = useState((asset.tags || []).join(', '))
  const [whySaved, setWhySaved] = useState(asset.why_saved || '')
  const [goalId, setGoalId] = useState(asset.goal_id || '')
  const [saving, setSaving] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [visionChanged, setVisionChanged] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [addingCategory, setAddingCategory] = useState(false)
  const [editError, setEditError] = useState('')
  const [originalCategory, setOriginalCategory] = useState(asset.category)
  const [creatingLinkedGoal, setCreatingLinkedGoal] = useState(false)
  const [linkedGoalName, setLinkedGoalName] = useState('')
  const [linkedGoalKind, setLinkedGoalKind] = useState('goal')
  const [linkedGoalError, setLinkedGoalError] = useState('')
  const [savingLinkedGoal, setSavingLinkedGoal] = useState(false)
  const [feedbackBusy, setFeedbackBusy] = useState(false)
  const [feedbackError, setFeedbackError] = useState('')
  const match = asset.topic_match
  const excerpt = asset.topic_match?.excerpt || excerptFromText(text, title)
  const textStatus = text.trim()
    ? 'Text extracted'
    : asset.text_status?.toLowerCase().includes('unavailable') ? 'OCR unavailable'
      : asset.text_status?.toLowerCase().includes('error') || asset.text_status?.toLowerCase().includes('timed out') ? 'OCR failed'
        : 'No text detected'

  useEffect(() => {
    if (expanded) return
    setGoalId(asset.goal_id || '')
    setCategory(asset.category || 'Unsorted')
    setOriginalCategory(asset.category)
    setText(asset.extracted_text || '')
    setEditError('')
  }, [asset.goal_id, asset.category, asset.extracted_text, expanded])

  async function rateMatch(item, action) {
    setFeedbackBusy(true)
    setFeedbackError('')
    try {
      await onTopicAction(item, action)
    } catch (error) {
      setFeedbackError(error.message)
    } finally {
      setFeedbackBusy(false)
    }
  }

  // Removing the only match can hide this card. Keep unsaved edits until close.
  useEffect(() => {
    if (!visionChanged || expanded) return
    onVisionChanged()
    setVisionChanged(false)
  }, [visionChanged, expanded, onVisionChanged])

  async function save(findCategories = false) {
    setSaving(true)
    setEditError('')
    try {
      await onSave(asset.id, { title, extracted_text: text, why_saved: whySaved, goal_id: goalId || null,
        category, original_category: originalCategory, tags: tags.split(','), find_categories: findCategories })
      setVisionChanged(false)
      setExpanded(false)
    } catch (err) {
      setEditError(err.message)
    } finally { setSaving(false) }
  }

  async function retryOcr() {
    setSaving(true)
    setEditError('')
    try {
      const updated = await onRetryOcr(asset.id)
      setText(updated.extracted_text)
      setOriginalCategory(updated.category)
      if (category === originalCategory) setCategory(updated.category)
    } catch (err) {
      setEditError(err.message)
    } finally { setSaving(false) }
  }

  async function remove() {
    if (window.confirm(`Delete ${asset.original_name} and its local original? Linked actions and your results will remain. Saved answers that cite this image will be removed.`)) await onDelete(asset.id)
  }

  async function addCategory(fields) {
    const savedName = await onCreateCategory(fields, true)
    setCategory(savedName)
    setAddingCategory(false)
  }

  async function addLinkedGoal() {
    const name = linkedGoalName.trim()
    if (!name || savingLinkedGoal) return
    setSavingLinkedGoal(true)
    setLinkedGoalError('')
    try {
      const item = await onCreateGoal(name, linkedGoalKind)
      setGoalId(item.id)
      setLinkedGoalName('')
      setCreatingLinkedGoal(false)
    } catch (error) {
      setLinkedGoalError(error.message)
    } finally {
      setSavingLinkedGoal(false)
    }
  }

  return <article className="asset-card">
    <div className="asset-summary">
      <div className="asset-image-wrap"><button className="image-preview-button" type="button" aria-label={`View screenshot: ${title}`} onClick={() => setPreviewOpen(true)}><img src={`/api/assets/${asset.id}/image`} alt="" loading="lazy" /><span className="preview-hint">View full size</span></button></div>
      <div className="asset-summary-copy">
        <div className="asset-summary-meta"><span className="category-badge">{asset.category || 'Unsorted'}</span><span className="ocr-state">{textStatus}</span><span className={`review-state ${asset.review_status || 'needs_review'}`} title={reviewStatus(asset.review_status).description}>{reviewStatus(asset.review_status).label}</span>{Boolean(text.trim()) && asset.embedding_status !== 'ready' && <span className="embedding-state">Semantic index unavailable</span>}</div>
        <h3>{title}</h3>
        {(!asset.visual_match || text.trim() && text.trim() !== title) && <p className="asset-excerpt">{excerpt}</p>}
        {showMatchIndicator && asset.match_type !== 'visual' && (asset.topic_match
          ? <TopicMatch match={asset.topic_match} onOpen={onOpenSource} />
          : <MatchIndicator asset={asset} />)}
        {showMatchIndicator && !visionChanged && <VisualMatch match={asset.visual_match} />}
        {showMatchIndicator && match?.goal && !expanded && <div className="library-match-feedback">
          <GoalFeedbackActions item={match} goal={match.goal} busy={feedbackBusy} onAction={rateMatch} />
          {feedbackError && <p role="alert">{feedbackError}</p>}
        </div>}
        {(asset.why_saved || asset.goal_name) && <div className="asset-personal-context">{asset.why_saved && <p><b>Your note:</b> {asset.why_saved}</p>}{asset.goal_name && <span>Linked {asset.goal_kind || 'goal/project'}: {asset.goal_name}</span>}</div>}
        <p className="asset-filename">File: {asset.original_name}</p>
        <div className="action-row">
        <button className="quiet-button review-button" type="button" disabled={feedbackBusy} aria-expanded={expanded} aria-controls={`editor-${asset.id}`} onClick={() => setExpanded(open => !open)}>
          {expanded ? 'Close editor' : asset.review_status === 'confirmed' ? 'Edit details' : 'Review screenshot'}
        </button>
        {!expanded && !(showMatchIndicator && match?.goal) && <UseIdea sources={[asset]} goalId={asset.goal_id} />}
        </div>
      </div>
    </div>
    {expanded && <div className="asset-editor" id={`editor-${asset.id}`}>
      <label className="field-label" htmlFor={`title-${asset.id}`}>Screenshot title</label>
      <div className="title-edit-row"><input id={`title-${asset.id}`} value={title} onChange={event => setTitle(event.target.value)} maxLength={120} /><button className="plain-button" type="button" onClick={() => setTitle(titleFromText(text, asset.original_name))}>Use suggested title</button></div>
      <label className="field-label" htmlFor={`ocr-${asset.id}`}>Extracted text <span>Search works automatically. Edit this only if you spot a mistake.</span></label>
      <textarea id={`ocr-${asset.id}`} value={text} onChange={event => setText(event.target.value)} placeholder="OCR text appears here. You can correct it." />
      <VisualContext api={api} assetId={asset.id} onChanged={() => showMatchIndicator ? setVisionChanged(true) : onVisionChanged()} />
      <label className="field-label personal-context-label" htmlFor={`why-${asset.id}`}>Your note · why you saved this <span>Kept separate from screenshot text and AI interpretations</span></label>
      <textarea id={`why-${asset.id}`} className="personal-note" value={whySaved} onChange={event => setWhySaved(event.target.value)} placeholder="Optional: what caught your attention, or how you might use it…" maxLength={2000} />
      <div className="edit-row">
        <div className="category-control">
          <label htmlFor={`category-${asset.id}`}>Category</label>
          <select id={`category-${asset.id}`} value={addingCategory ? '__add_new__' : category} onChange={event => {
            if (event.target.value === '__add_new__') setAddingCategory(true)
            else { setCategory(event.target.value); setAddingCategory(false) }
          }}>
            {!categories.includes(category) && <option value={category}>{category}</option>}
            {categories.map(option => <option key={option} value={option}>{option}</option>)}
            <option value="__add_new__">＋ Add a category…</option>
          </select>
          {addingCategory && <CategoryForm api={api} inline onSave={addCategory} onCancel={() => setAddingCategory(false)} />}
        </div>
        <label htmlFor={`tags-${asset.id}`}>Tags
          <input id={`tags-${asset.id}`} value={tags} onChange={event => setTags(event.target.value)} placeholder="Separate tags with commas" />
        </label>
        <div className="goal-link-control">
          <label htmlFor={`goal-${asset.id}`}>Link to a goal or project
          <select id={`goal-${asset.id}`} value={creatingLinkedGoal ? '__create__' : goalId} onChange={event => {
            if (event.target.value === '__create__') setCreatingLinkedGoal(true)
            else { setGoalId(event.target.value); setCreatingLinkedGoal(false); setLinkedGoalError('') }
          }}>
            <option value="">No link</option>
            {goals.map(item => <option key={item.id} value={item.id}>{item.kind === 'goal' ? 'Goal' : 'Project'} · {item.name}</option>)}
            <option value="__create__">＋ Create a goal or project…</option>
          </select></label>
          {creatingLinkedGoal && <div className="goal-inline-create">
            <select aria-label="New item type" value={linkedGoalKind} onChange={event => setLinkedGoalKind(event.target.value)}><option value="goal">Goal</option><option value="project">Project</option></select>
            <input aria-label="New goal or project name" value={linkedGoalName} onChange={event => setLinkedGoalName(event.target.value)} onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); addLinkedGoal() } }} placeholder="Name your goal or project" maxLength={120} autoFocus />
            <button className="quiet-button" type="button" onClick={addLinkedGoal} disabled={!linkedGoalName.trim() || savingLinkedGoal}>{savingLinkedGoal ? 'Creating…' : 'Create'}</button>
            <button className="plain-button" type="button" onClick={() => { setCreatingLinkedGoal(false); setLinkedGoalError('') }}>Cancel</button>
            {linkedGoalError && <p role="alert">{linkedGoalError}</p>}
          </div>}
        </div>
      </div>
      {editError && <p role="alert" className="category-error">{editError}</p>}
      <div className="asset-actions">
        {!['confirmed', 'category_confirmed'].includes(asset.review_status) && category === originalCategory &&
          <button className="quiet-button" onClick={() => save(true)} disabled={saving || addingCategory}>Save &amp; find matches</button>}
        <button className="primary-button" onClick={() => save()} disabled={saving || addingCategory}>{saving ? 'Saving…' : 'Save & mark reviewed'}</button>
        {!text && <button className="quiet-button" onClick={retryOcr} disabled={saving}>{saving ? 'Reading…' : 'Retry local OCR'}</button>}
        {Boolean(text.trim()) && asset.embedding_status !== 'ready' && <button className="quiet-button" onClick={() => onRetryEmbedding(asset.id)} disabled={saving}>Retry local semantic indexing</button>}
        <button className="danger-button" onClick={remove} disabled={saving}>Delete Screenshot</button>
      </div>
    </div>}
    {previewOpen && <ScreenshotPreview id={asset.id} title={title} caption={asset.original_name}
      goalId={match?.goal?.id || selectedGoalId} onClose={() => setPreviewOpen(false)} />}
  </article>
}

function SignIn({ configured, onLogin }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try { await onLogin(password) }
    catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  return <main className="signin-shell"><form className="signin-card" onSubmit={submit}>
    <img className="brand-symbol" src="/icons/mindvault-512.png" alt="MindVault" /><span className="micro">YOUR PRIVATE LIBRARY</span><h1>{configured ? 'Welcome back.' : 'Set up MindVault.'}</h1>
    {configured ? <><p>Sign in to open the screenshots stored on this Mac.</p><label htmlFor="mindvault-password">Owner password</label><input id="mindvault-password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required />
      {error && <p className="signin-error" role="alert">{error}</p>}<button className="primary-button" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button></> : <><p>Before opening the local network app, set an owner password in Terminal:</p><code>cd mindvault/next/api<br />.venv/bin/python -m app.auth_cli set-password</code><p>Choose at least 14 characters. The password hash stays on this Mac.</p></>}
    <small>MindVault keeps your screenshots and local model data on this Mac.</small>
  </form></main>
}

export default function App() {
  const [authState, setAuthState] = useState('checking')
  const [{ view, topicId }, setRoute] = useState(libraryRoute)
  const evaluating = view === 'evaluation'
  const [assets, setAssets] = useState([])
  const [librarySummary, setLibrarySummary] = useState({ total_count: 0, library_total_count: 0, category_count: 0, page: 1, page_size: 24, page_count: 0 })
  const [categories, setCategories] = useState([])
  const [archivedCategories, setArchivedCategories] = useState([])
  const [goals, setGoals] = useState([])
  const [query, setQuery] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [sortOrder, setSortOrder] = useState('newest')
  const [page, setPage] = useState(1)
  const [selectedGoalId, setSelectedGoalId] = useState('')
  const [showGoalForm, setShowGoalForm] = useState(false)
  const [showCategoryForm, setShowCategoryForm] = useState(false)
  const [categoryScan, setCategoryScan] = useState(null)
  const [topicData, setTopicData] = useState(null)
  const [topicError, setTopicError] = useState('')
  const [topicLoading, setTopicLoading] = useState(true)
  const [previewId, setPreviewId] = useState(null)
  const [suggestionPreview, setSuggestionPreview] = useState(null)
  const [briefingVersion, setBriefingVersion] = useState(0)
  const [activityVersion, setActivityVersion] = useState(0)
  const [goalVersion, setGoalVersion] = useState(0)
  const topicSequence = useRef(0)
  const previewNode = previewId && topicData?.nodes.find(node => node.id === previewId)
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [captureOpen, setCaptureOpen] = useState(false)
  const [captureWhy, setCaptureWhy] = useState('')
  const [captureGoal, setCaptureGoal] = useState('')
  const [captureVision, setCaptureVision] = useState(false)
  const [newGoalName, setNewGoalName] = useState('')
  const [newGoalKind, setNewGoalKind] = useState('goal')
  const [goalError, setGoalError] = useState('')
  const uploadRef = useRef(null)
  const captureDialogRef = useRef(null)
  const assetLoadSequence = useRef(0)
  const lastAssetRequest = useRef([])
  const total = librarySummary.library_total_count
  const discovery = useCategoryIdeas(api,
    authState === 'signed-in' && ['library', 'categories'].includes(view) ? view : null, total, categoryScan)
  const visibleAssets = assets
  const selectedGoal = goals.find(item => item.id === selectedGoalId)

  async function loadAssets(search = query, requestedPage = page, requestedCategory = categoryFilter, requestedSort = sortOrder, requestedGoalId = selectedGoalId) {
    lastAssetRequest.current = [search, requestedPage, requestedCategory, requestedSort, requestedGoalId]
    const requestSequence = ++assetLoadSequence.current
    const params = new URLSearchParams({ page: String(requestedPage), category: requestedCategory, sort_by: requestedSort })
    if (search) params.set('q', search)
    if (requestedGoalId) params.set('goal_id', requestedGoalId)
    const result = await api(`/api/assets?${params.toString()}`)
    if (requestSequence !== assetLoadSequence.current) return
    setAssets(result.items)
    setLibrarySummary(result)
  }

  function navigate(nextView, nextTopicId = null, search = '', filters = {}) {
    const hash = nextView === 'map' && nextTopicId ? `map/${nextTopicId}` : nextView
    if (window.location.hash.slice(1) !== hash) window.location.hash = hash
    setRoute(libraryRoute())
    if (nextView === 'home' || nextView === 'library') {
      setQuery(search)
      setCategoryFilter(filters.category || 'all')
      setSortOrder(search ? 'relevance' : 'newest')
      setPage(1)
      setSelectedGoalId(filters.goalId || '')
      if (!search) loadAssets('', 1, filters.category || 'all', 'newest', filters.goalId || '').catch(error => setNotice(error.message))
    }
  }

  function openSource(item, goalId) {
    setSuggestionPreview({ id: item.id, title: item.title || item.filename, goalId })
  }

  async function rateTopic(item, action) {
    await api(`/api/goals/${item.goal.id}/recommendations/${item.id}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }),
    })
    if (action === 'link' || action === 'unlink') {
      await Promise.all([loadGoals(), loadTopics()])
    }
    // Two cards can be rated while a refresh is in flight. Refresh the current
    // filters after each write, even if another write already triggered a load.
    await loadAssets(...lastAssetRequest.current)
  }

  async function loadCategories() {
    const result = await api('/api/categories')
    setCategories(result.items)
    setArchivedCategories(result.archived || [])
    return [...result.items, ...(result.archived || [])]
  }

  async function refreshCategories() {
    discovery.refresh()
    const names = await loadCategories()
    const filter = names.includes(categoryFilter) ? categoryFilter : 'all'
    setCategoryFilter(filter)
    setPage(1)
    await Promise.all([loadAssets(query, 1, filter), loadTopics()])
  }

  async function loadGoals() {
    const result = await api('/api/goals')
    setGoals(result.items)
  }

  async function createGoalRecord(name, kind = 'goal') {
    const cleanedName = name.trim()
    if (!cleanedName) throw new Error('Enter a name first.')
    const result = await api('/api/goals', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: cleanedName, kind }) })
    await loadGoals()
    setNotice(result.created ? `${kind === 'goal' ? 'Goal' : 'Project'} created.` : `Using ${result.kind}: ${result.name}`)
    return result
  }

  async function createGoal() {
    const name = newGoalName.trim()
    if (!name) return
    setGoalError('')
    try {
      const result = await createGoalRecord(name, newGoalKind)
      if (captureOpen) setCaptureGoal(result.id)
      setNewGoalName('')
      setShowGoalForm(false)
    } catch (error) { setGoalError(error.message) }
  }

  function openGoalForm(kind) {
    setNewGoalKind(kind)
    setNewGoalName('')
    setGoalError('')
    setShowGoalForm(true)
  }

  async function createCategory(fields, inline = false) {
    const result = await api('/api/categories', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(fields),
    })
    setCategories(current => current.includes(result.name)
      ? current
      : [...current, result.name].sort((a, b) => a.localeCompare(b)))
    setCategoryScan({ name: result.name, report: result.report, inline })
    setShowCategoryForm(false)
    const count = result.report.matches.filter(match => match.category === result.name).length
    const message = result.created ? 'Category added.' : 'Category already exists. Existing settings kept.'
    setNotice(message + ' ' + result.report.total + ' checked · ' + count + ' matches for ' + result.name + '.' +
      (inline ? ' Save the screenshot to confirm this category.' : ''))
    return result.name
  }

  async function refreshCategoryResults() {
    discovery.refresh()
    const params = [...lastAssetRequest.current]
    params[1] = 1
    setPage(1)
    await Promise.all([loadAssets(...params), loadTopics()])
  }

  async function loadTopics() {
    const sequence = ++topicSequence.current
    setTopicLoading(true)
    setTopicError('')
    try {
      const data = await api('/api/topics')
      if (sequence === topicSequence.current) setTopicData(data)
    } catch (error) {
      if (sequence === topicSequence.current) setTopicError(`Could not load library topics. ${error.message}`)
    } finally {
      if (sequence === topicSequence.current) setTopicLoading(false)
    }
  }

  async function login(password) {
    await api('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) })
    setAuthState('signed-in')
  }

  async function logout() {
    await api('/api/auth/logout', { method: 'POST' })
    setAuthState('signed-out')
  }

  async function saveTopicFeedback(id, state) {
    await api(`/api/topics/${id}/feedback`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state }),
    })
    await loadTopics()
  }

  async function refreshLinks() {
    try {
      await Promise.all([loadAssets(), loadGoals(), loadTopics()])
    } catch (error) {
      setNotice(`Link saved. Could not refresh the library. ${error.message}`)
    }
  }

  useEffect(() => {
    const changeRoute = () => {
      setRoute(libraryRoute())
      setPreviewId(null)
      setSuggestionPreview(null)
    }
    window.addEventListener('hashchange', changeRoute)
    return () => window.removeEventListener('hashchange', changeRoute)
  }, [])

  useEffect(() => {
    api('/api/auth/status').then(status => setAuthState(status.authenticated ? 'signed-in' : status.configured ? 'signed-out' : 'not-configured'))
      .catch(() => setAuthState('signed-out'))
    const expire = () => setAuthState('signed-out')
    window.addEventListener('mindvault-auth-required', expire)
    return () => window.removeEventListener('mindvault-auth-required', expire)
  }, [])

  useEffect(() => {
    if (authState !== 'signed-in') {
      ++topicSequence.current
      setTopicData(null)
      setPreviewId(null)
      setSuggestionPreview(null)
      return
    }
    // A direct evaluation link should open without preloading search results or suggestions.
    if (evaluating) return
    loadAssets('', 1).catch(error => setNotice(error.message))
    loadTopics(); loadCategories().catch(error => setNotice(error.message)); loadGoals().catch(error => setNotice(error.message))
  }, [authState, evaluating])

  useEffect(() => {
    if (authState !== 'signed-in' || evaluating) return undefined
    const timer = setTimeout(() => loadAssets(query).catch(error => setNotice(error.message)), 180)
    return () => clearTimeout(timer)
  }, [query, categoryFilter, sortOrder, page, selectedGoalId, authState, evaluating])

  useEffect(() => {
    if (view !== 'library' || authState !== 'signed-in') {
      setCategoryScan(null)
      setShowCategoryForm(false)
      return
    }
    const refresh = () => {
      if (!document.hidden) loadCategories().catch(error => setNotice(error.message))
    }
    refresh()
    document.addEventListener('visibilitychange', refresh)
    return () => document.removeEventListener('visibilitychange', refresh)
  }, [view, authState])

  function startCapture() {
    setCaptureWhy('')
    setCaptureGoal('')
    setCaptureVision(false)
    setCaptureOpen(true)
  }

  useEffect(() => {
    const dialog = captureDialogRef.current
    if (!dialog) return
    if (captureOpen && !dialog.open) dialog.showModal()
    if (!captureOpen && dialog.open) dialog.close()
  }, [captureOpen])

  async function uploadFiles(files) {
    if (!files.length || busy) return
    setBusy(true)
    setCaptureOpen(false)
    setNotice('')
    let added = 0
    let duplicates = 0
    let skippedEntries = 0
    const failures = []
    const newIds = []
    try {
      for (const file of files) {
        const body = new FormData()
        body.append('file', file)
        body.append('why_saved', captureWhy)
        if (captureGoal) body.append('goal_id', captureGoal)
        try {
          if (file.name.toLowerCase().endsWith('.zip')) {
            const result = await api('/api/import-zip', { method: 'POST', body })
            added += result.items.filter(item => !item.duplicate).length
            newIds.push(...result.items.filter(item => !item.duplicate).map(item => item.id))
            duplicates += result.items.filter(item => item.duplicate).length
            skippedEntries += result.skipped
          } else {
            const result = await api('/api/assets', { method: 'POST', body })
            if (result.duplicate) duplicates += 1
            else { added += 1; newIds.push(result.id) }
          }
        } catch (error) {
          failures.push(`${file.name}: ${error.message}`)
        }
      }
      const summary = []
      if (captureVision && newIds.length) {
        let analyzed = 0
        let lastError = ''
        for (const [index, id] of newIds.entries()) {
          setNotice(`Screenshots saved. Analyzing image ${index + 1} of ${newIds.length} on your Mac. Keep this tab open.`)
          try {
            await api(`/api/assets/${id}/vision?on_upload=true`, { method: 'POST' })
            analyzed++
          } catch (err) {
            lastError = err.message
          }
        }
        summary.push(`Visual context saved for ${analyzed} of ${newIds.length}.`)
        if (lastError) summary.push(lastError)
      }
      if (added) setCategoryScan({})
      if (added) summary.push(`${added} screenshot${added === 1 ? '' : 's'} added.`)
      if (duplicates) summary.push(`${duplicates} already in your library.`)
      if (skippedEntries) summary.push(`${skippedEntries} ZIP entr${skippedEntries === 1 ? 'y' : 'ies'} skipped.`)
      if (failures.length) summary.push(`Could not upload: ${failures.join('; ')}`)
      if (!summary.length) summary.push('No screenshots were added.')
      setNotice(summary.join(' '))
      setPage(1)
      setQuery('')
      try {
        await loadAssets('', 1)
        await Promise.allSettled([loadGoals(), loadTopics()])
      } catch (error) {
        setNotice(`${summary.join(' ')} Library refresh failed: ${error.message}`)
      }
    } catch (error) { setNotice(error.message) }
    finally { setBusy(false); if (uploadRef.current) uploadRef.current.value = ''; setCaptureOpen(false) }
  }

  async function saveAsset(id, changes) {
    await api(`/api/assets/${id}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes),
    })
    setNotice('Screenshot details saved locally.')
    setCategoryScan(changes.find_categories ? { assetId: id } : {})
    await Promise.all([loadAssets(), loadTopics(), loadGoals()])
  }

  function refreshVision() {
    setCategoryScan({})
    if (query.trim()) loadAssets().catch(error => setNotice(error.message))
  }

  async function deleteAsset(id) {
    await api(`/api/assets/${id}`, { method: 'DELETE' })
    setNotice('Screenshot and local original deleted.')
    setCategoryScan({})
    await Promise.all([loadAssets(), loadTopics(), loadGoals()])
  }

  async function retryOcr(id) {
    const updated = await api(`/api/assets/${id}/ocr`, { method: 'POST' })
    setCategoryScan({})
    setNotice('Local OCR complete. Review the extracted text.')
    await Promise.all([loadAssets(), loadTopics()])
    return updated
  }

  async function retryEmbedding(id) {
    try {
      const result = await api(`/api/assets/${id}/embedding`, { method: 'POST' })
      setCategoryScan({})
      setNotice(result.embedding_status === 'ready' ? 'Local semantic index refreshed.' : 'Local embedding model is unavailable; keyword search still works.')
      await Promise.all([loadAssets(), loadTopics()])
    } catch (error) { setNotice(error.message) }
  }

  async function ask(event) {
    event.preventDefault()
    const prompt = question.trim()
    if (!prompt || busy) return
    setQuestion('')
    setMessages(old => [...old, { role: 'user', text: prompt }])
    setBusy(true)
    try {
      const result = await askLibrary(prompt)
      setMessages(old => [...old, { role: 'assistant', text: result.answer, reply: result, question: prompt }])
    } catch (error) { setMessages(old => [...old, { role: 'assistant', text: error.message }]) }
    finally { setBusy(false) }
  }

  if (authState === 'checking') return <main className="signin-shell"><p>Opening MindVault…</p></main>
  if (authState !== 'signed-in') return <SignIn configured={authState !== 'not-configured'} onLogin={login} />

  const activeSection = ['map', 'categories'].includes(view) ? 'library' : view
  const home = view === 'home'
  return <ActionProvider api={api} goals={goals} onOpen={openSource}
    onView={() => { navigate('actions'); window.scrollTo(0, 0) }}
    onChanged={() => {
      setBriefingVersion(v => v + 1)
      setGoalVersion(v => v + 1)
      setActivityVersion(v => v + 1)
    }}>
    <div className={home ? 'app-shell home-view' : 'app-shell'}>
    <aside className="sidebar">
      <a className="brand" href="#home" onClick={() => navigate('home')}><img className="brand-symbol" src="/icons/mindvault-512.png" alt="" /><span>mindvault<small>YOUR IDEAS, CONNECTED</small></span></a>
      <div className="nav-label">YOUR SPACE</div>
      <nav>
        {navigation.map(({ page, label, icon }) => (
          <button key={page} className={activeSection === page ? 'nav-item active' : 'nav-item'}
            aria-current={activeSection === page ? 'page' : undefined} onClick={() => navigate(page)}>
            <img src={icon} alt="" /> {label}
            {page === 'library' && !evaluating && <b>{total}</b>}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <rect x="5" y="10" width="14" height="11" rx="3" /><path d="M8 10V7a4 4 0 0 1 8 0v3" />
        </svg>
        Stored on this Mac <small>Learning prototype</small>
      </div>
    </aside>

    <main className="main-area">
      <header className="topbar">
        {home ? <h1>Today</h1> : evaluating ? <div>
          <span className="micro">PRIVATE PILOT</span>
          <h1>Search evaluation</h1>
        </div> : <div>
          <span className="micro">{view === 'evolution' ? 'MINDVAULT · VISUAL GUIDE' : 'YOUR SCREENSHOT LIBRARY'}</span>
          <h1>{view === 'evolution' ? 'Product evolution' : view === 'categories' ? 'Manage categories' : view === 'actions' ? 'Actions' : view === 'analytics' ? 'Library analytics' : (view === 'library' || view === 'map') ? 'Your screenshot library.' : 'Ask your library.'}</h1>
        </div>}
        <div className="topbar-actions">
          {!evaluating && <button className="primary-button" onClick={startCapture} disabled={busy}>
            <svg width="17" height="17" viewBox="0 0 16 16" aria-hidden="true">
              <path d="M2 8h12M8 2v12" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            </svg>
            Add screenshots
          </button>}
          {!home && <button className="plain-button" onClick={logout}>Sign out</button>}
        </div>
        <input ref={uploadRef} type="file" accept="image/png,image/jpeg,image/webp,.zip,application/zip" multiple hidden
          onChange={event => uploadFiles(Array.from(event.target.files || []))} />
      </header>

      <dialog ref={captureDialogRef} className="capture-dialog" aria-labelledby="capture-title" onClose={() => setCaptureOpen(false)}>
        <form method="dialog" className="capture-modal" onSubmit={event => { event.preventDefault(); if (uploadRef.current) { uploadRef.current.click() } }}>
          <button className="dialog-close" type="button" aria-label="Close" onClick={() => setCaptureOpen(false)}>×</button>
          <span className="micro">ADD TO YOUR LIBRARY</span><h2 id="capture-title">What made you save it?</h2>
          <p className="capture-help">Optional context for you. It stays separate from text read from the screenshot and AI interpretations.</p>
          <label htmlFor="capture-note">Why I saved this</label><textarea id="capture-note" value={captureWhy} onChange={event => setCaptureWhy(event.target.value)} placeholder="A thought, reminder, or how you might use it…" maxLength={2000} />
          <label htmlFor="capture-goal">Link to a goal or project <span>(optional)</span></label><select id="capture-goal" value={captureGoal} onChange={event => setCaptureGoal(event.target.value)}><option value="">No link</option>{goals.map(item => <option key={item.id} value={item.id}>{item.kind === 'goal' ? 'Goal' : 'Project'} · {item.name}</option>)}</select>
          <div className="new-goal-row"><select aria-label="New item type" value={newGoalKind} onChange={event => setNewGoalKind(event.target.value)}><option value="goal">Goal</option><option value="project">Project</option></select><input aria-label="New goal or project name" value={newGoalName} onChange={event => setNewGoalName(event.target.value)} placeholder="Create a goal or project" maxLength={120} /><button type="button" className="quiet-button" onClick={createGoal} disabled={!newGoalName.trim()}>Create</button></div>
          {goalError && <p className="category-error" role="alert">{goalError}</p>}
          <p className="batch-note">This note and link will apply to each selected image in this batch. You can edit either later.</p>
          <label className="vision-option"><input type="checkbox" checked={captureVision} onChange={event => setCaptureVision(event.target.checked)} />
            Use local vision for these images</label>
          <p className="batch-note">Optional. Local AI describes each image to help with categories, search and Ask. This takes extra time per image. Keep this tab open until it finishes.</p>
          <div className="capture-actions"><button type="button" className="plain-button" onClick={() => setCaptureOpen(false)}>Cancel</button><button type="submit" className="primary-button">Choose screenshots</button></div>
        </form>
      </dialog>

      {!evaluating && notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice('')}>×</button></div>}

      {evaluating && <HumanEvaluation api={api} />}

      {view === 'actions' && <ActionsPage />}

      {view === 'analytics' && <>
        <LibraryAnalytics api={api} librarySize={total} refreshToken={activityVersion}
          onBrowse={filters => navigate('library', null, '', filters)} />
        <ActivityHistory api={api} refreshToken={activityVersion}
          onChange={() => setActivityVersion(v => v + 1)} onOpen={openSource} />
      </>}

      {home && <div className="home-content">
        <DailyBriefing api={api} refreshToken={`${briefingVersion}-${total}`} onOpen={openSource}
          onBrowse={() => navigate('library')} onActivity={() => setActivityVersion(v => v + 1)} />
        <GoalSuggestions api={api} goals={goals} librarySize={total}
          refreshToken={goalVersion} onActivity={() => setBriefingVersion(v => v + 1)}
          onOpen={openSource} onLinked={refreshLinks}
          onCreateGoal={() => { navigate('library'); openGoalForm('goal') }} />
        <TopicCards data={topicData} loading={topicLoading} error={topicError} onRefresh={loadTopics}
          onFeedback={saveTopicFeedback} onExploreTopic={id => navigate('map', id)} onOpenAsset={setPreviewId} />
      </div>}

      {['library', 'map', 'categories'].includes(view) && <div className="library-view-switch" role="group" aria-label="Library view">
        <button type="button" aria-pressed={view === 'library'} onClick={() => navigate('library')}>List</button>
        <button type="button" aria-pressed={view === 'map'} onClick={() => navigate('map')}>Map</button>
        <button type="button" aria-pressed={view === 'categories'} onClick={() => navigate('categories')}>Manage categories
          {view === 'library' && discovery.count > 0 && <span className="idea-badge">{discovery.count} {discovery.count === 1 ? 'idea' : 'ideas'}</span>}
        </button>
      </div>}

      {view === 'categories' && <ManageCategories api={api} total={total} onChange={refreshCategories}
        discovery={discovery} onOpen={openSource}
        onBrowse={category => navigate('library', null, '', { category })}
        onReview={category => { navigate('library'); setCategoryScan({ review: category }) }} />}

      {view === 'map' && <>
        {topicError && <div role="alert" className="notice">{topicError}<button type="button" onClick={loadTopics}>Retry</button></div>}
        {topicData ? <LibraryMap key={topicId || 'all'} data={topicData} initialTopicId={topicId} onOpenAsset={setPreviewId} />
          : topicLoading && <p role="status">Loading your library map…</p>}
      </>}

      {view === 'library' && <>
        <div className="library-tools">
          <div><span className="micro">YOUR COLLECTION</span><h2>{query ? 'Search results' : `${total} saved screenshots`}</h2><p className="result-summary">{query ? `${librarySummary.total_count} matching screenshots` : 'Browse, sort, and filter the screenshots you’ve saved.'}</p></div>
          <div className="search-box"><span>⌕</span><input aria-label="Search screenshots" value={query} onChange={event => { const value = event.target.value; setQuery(value); setPage(1); setSortOrder(value.trim() ? 'relevance' : 'newest') }} placeholder="Search text, notes or visual clues…" />{query && <button className="search-clear" type="button" aria-label="Clear search" onClick={() => { setQuery(''); setPage(1); setSortOrder('newest') }}>×</button>}</div>
        </div>
        <div className="library-filterbar">
          <label className="library-filter category-filter"><span>Category</span><select value={categoryFilter} onChange={event => { setCategoryFilter(event.target.value); setPage(1) }}><option value="all">All categories</option>{categories.map(name => <option key={name} value={name}>{name}</option>)}{archivedCategories.length > 0 && <optgroup label="Archived">{archivedCategories.map(name => <option key={name} value={name}>{name}</option>)}</optgroup>}</select></label>
          <label className="library-filter goal-filter"><span>Goal or project</span><select aria-label="Filter by goal or project" value={selectedGoalId} onChange={event => { setSelectedGoalId(event.target.value); setPage(1) }}><option value="">All goals and projects</option><optgroup label="Goals">{goals.filter(item => item.kind === 'goal').map(item => <option key={item.id} value={item.id}>{item.name} · {item.screenshot_count}</option>)}</optgroup><optgroup label="Projects">{goals.filter(item => item.kind === 'project').map(item => <option key={item.id} value={item.id}>{item.name} · {item.screenshot_count}</option>)}</optgroup></select></label>
          <label>Sort by<select value={sortOrder} onChange={event => { setSortOrder(event.target.value); setPage(1) }}>{query && <option value="relevance">Most relevant</option>}<option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="title">Title A–Z</option></select></label>
          <button className="quiet-button category-action" type="button" onClick={() => setShowCategoryForm(open => !open)}>{showCategoryForm ? 'Close category form' : '＋ Add category'}</button>
          <button className="quiet-button goal-action" type="button" onClick={() => openGoalForm('goal')}>＋ Add goal</button>
          <button className="quiet-button project-action" type="button" onClick={() => openGoalForm('project')}>＋ Add project</button>
        </div>
        {showCategoryForm && <CategoryForm api={api} onSave={createCategory} onCancel={() => setShowCategoryForm(false)} />}
        <CategoryReview api={api} scan={categoryScan} onOpen={openSource} onReviewed={refreshCategoryResults} />
        <details className="review-guide">
          <summary>What do the review labels mean?</summary>
          <div>
            <p>MindVault uses text, keywords, confirmed examples and any saved visual context. Open Category suggestions to review the matches.</p>
            <ul>
              <li><b>Check category</b> — confirm or change the suggested category and OCR text.</li>
              <li><b>Needs a category</b> — choose one if useful, or leave it Unsorted.</li>
              <li><b>Category confirmed</b> — you approved the category. You can still check the screenshot text.</li>
              <li><b>Reviewed by you</b> — you saved the screenshot from the review editor.</li>
            </ul>
            <p>Open <b>Review screenshot</b>, check the extracted text and category, then choose <b>Save &amp; mark reviewed</b>.</p>
          </div>
        </details>
        {showGoalForm && <form className="goal-create-form" onSubmit={event => { event.preventDefault(); createGoal() }}>
          <label htmlFor="goal-name">{newGoalKind === 'goal' ? 'New goal' : 'New project'}<input id="goal-name" value={newGoalName} onChange={event => setNewGoalName(event.target.value)} placeholder={newGoalKind === 'goal' ? 'e.g. Build a consistent exercise habit' : 'e.g. Kitchen renovation'} maxLength={120} autoFocus /></label>
          <button className="primary-button" type="submit" disabled={!newGoalName.trim()}>{newGoalKind === 'goal' ? 'Create goal' : 'Create project'}</button>
          <button className="plain-button" type="button" onClick={() => { setShowGoalForm(false); setGoalError('') }}>Cancel</button>
          {goalError && <p role="alert">{goalError}</p>}
        </form>}
        {selectedGoal && <div className="active-goal-filter">
          <span>Linked only · <b>{selectedGoal.name}</b></span>
          <button className="plain-button" type="button"
            onClick={() => navigate('library', null, selectedGoal.name)}>Search all related</button>
          <button className="plain-button" type="button" onClick={() => { setSelectedGoalId(''); setPage(1) }}>Clear filter</button>
        </div>}
        {visibleAssets.length ? <div className="asset-grid">{visibleAssets.map(asset => <AssetCard key={asset.id} asset={asset} categories={categories} goals={goals} showMatchIndicator={Boolean(query.trim())} onOpenSource={openSource} onTopicAction={rateTopic} selectedGoalId={selectedGoalId} onCreateCategory={createCategory} onCreateGoal={createGoalRecord} onSave={saveAsset} onDelete={deleteAsset} onRetryOcr={retryOcr} onRetryEmbedding={retryEmbedding} onVisionChanged={refreshVision} />)}</div> : <div className="empty-state"><span>▧</span><h3>{selectedGoal ? `No screenshots linked to this ${selectedGoal.kind} yet` : query.trim() ? 'No close matches' : categoryFilter !== 'all' ? 'No screenshots match this category' : 'Your library is ready for its first idea'}</h3><p>{selectedGoal ? 'Add or edit screenshots to link them here.' : query.trim() ? 'No screenshot matched those words or was semantically close enough. Try a different phrase.' : categoryFilter !== 'all' ? 'Try another category or show all categories.' : 'Choose screenshots you want to keep. You can link them to a goal or project later.'}</p>{selectedGoal ? <button className="quiet-button" onClick={() => navigate('library')}>Show all screenshots</button> : query.trim() || categoryFilter !== 'all' ? <button className="quiet-button" onClick={() => { setQuery(''); setCategoryFilter('all'); setSortOrder('newest'); setPage(1) }}>Clear filters</button> : <button className="primary-button" onClick={startCapture}>＋ Add screenshots</button>}</div>}
        <div className="page-controls"><span>{librarySummary.total_count ? `Page ${page} of ${librarySummary.page_count} · ${librarySummary.total_count} results` : 'No results'}</span><div><button className="quiet-button" disabled={page <= 1} onClick={() => setPage(current => Math.max(1, current - 1))}>Previous</button><button className="quiet-button" disabled={page >= librarySummary.page_count} onClick={() => setPage(current => Math.min(librarySummary.page_count, current + 1))}>Next</button></div></div>
      </>}

      {view === 'ask' && <section className="chat-layout"><div className="chat-intro"><span className="micro">ASK YOUR LIBRARY</span><h2>What have you saved<br />about <em>the things you care about?</em></h2><p>Visual clues can help find screenshots. Check each citation against the original text, your notes or a linked goal or project.</p><div className="prompt-chips"><button onClick={() => setQuestion('What recipes did I save?')}>What recipes did I save?</button><button onClick={() => setQuestion('What ideas have I saved about AI agents?')}>Ideas about AI agents</button><button onClick={() => setQuestion('What themes appear across my library?')}>Themes across my library</button></div></div>
          <div className="chat-panel"><div className="chat-history">{messages.length === 0 ? (
            <div className="chat-empty">
              <img className="chat-empty-logo" src="/icons/mindvault.svg" alt="" width="180" height="180" />
              <p>Try a question, and MindVault will show which screenshots support the answer.</p>
            </div>
          ) : messages.map((message, index) => <article className={`message ${message.role}`} key={`${index}-${message.role}`}><div className="message-content"><div className="message-speaker">{message.role === 'user' ? <><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="3.5"/><path d="M4.5 20c.6-4 3.1-6 7.5-6s6.9 2 7.5 6"/></svg><span>You</span></> : <><img src="/icons/mindvault-32.png" alt=""/><span>MindVault</span></>}</div><p className="message-text">{message.text}</p>
            {message.reply && <ReplyDetails reply={message.reply} question={message.question} onOpen={openSource}
              onBrowse={term => navigate('library', null, term)} />}</div></article>)}{busy && <div className="thinking">Searching your saved screenshots…</div>}</div><form className="chat-compose" onSubmit={ask}><input value={question} onChange={event => setQuestion(event.target.value)} placeholder="Ask about your saved screenshots…" /><button disabled={busy || !question.trim()} aria-label="Send question">↗</button></form></div>
        </section>}
      {previewNode && <ScreenshotPreview id={previewNode.id} title={previewNode.title || previewNode.filename}
        caption={previewNode.filename} onClose={() => setPreviewId(null)} />}
      {suggestionPreview && <ScreenshotPreview id={suggestionPreview.id} title={suggestionPreview.title}
        goalId={suggestionPreview.goalId} caption="Original screenshot" onClose={() => {
          if (suggestionPreview.goalId) setGoalVersion(v => v + 1)
          if (view === 'analytics') setActivityVersion(v => v + 1)
          setSuggestionPreview(null)
        }} />}
      {view === 'evolution' && <ProductEvolution api={api} askLibrary={askLibrary} librarySize={total}
        graph={topicLoading ? null : topicData} mapError={topicError} refreshGraph={loadTopics}
        onOpen={openSource} onBrowse={(term, category) => navigate('library', null, term, { category })} />}
      <footer>
        <div className="footer-links">
          {view !== 'evolution' && <button className="link-button story-link" onClick={() => navigate('evolution')}>Product evolution</button>}
          {!evaluating && <button className="link-button story-link" onClick={() => navigate('evaluation')}>Search evaluation</button>}
        </div>
        {home ? <button className="plain-button" onClick={logout}>Sign out</button>
          : 'MindVault · A local learning prototype · AI suggestions are interpretations, not your beliefs'}
      </footer>
    </main>
    </div>
  </ActionProvider>
}
