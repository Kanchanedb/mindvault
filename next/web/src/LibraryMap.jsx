import React, { useEffect, useId, useMemo, useRef, useState } from 'react'
import './LibraryMap.css'
import { UseIdea } from './Actions'

const COLORS = ['#3159b4', '#287461', '#754895', '#97602e', '#366f91', '#975566']
const UNGROUPED = 'map:ungrouped'
const UNINDEXED = 'map:unindexed'
const MIN_SCORE = 0.62

function nameOf(node) {
  return node.title || node.filename || 'Untitled screenshot'
}

function shortLabel(label, width) {
  const max = Math.max(12, Math.floor(width / 7.5))
  return label.length > max ? label.slice(0, max - 1) + '…' : label
}

function indexGraph(data) {
  const { nodes, edges, topics } = data
  const byId = new Map(nodes.map(node => [node.id, node]))
  const groups = new Map(topics.map((topic, i) => [topic.id, {
    ...topic, color: COLORS[i % COLORS.length], nodes: [],
  }]))
  groups.set(UNGROUPED, { id: UNGROUPED, title: 'Other screenshots', color: '#617087', nodes: [] })
  groups.set(UNINDEXED, { id: UNINDEXED, title: 'Awaiting semantic index', color: '#777675', nodes: [] })
  const groupOf = new Map()
  const neighbors = new Map()
  for (const node of nodes) {
    const groupId = groups.has(node.topic_id) ? node.topic_id : node.indexed === false ? UNINDEXED : UNGROUPED
    groupOf.set(node.id, groupId)
    groups.get(groupId).nodes.push(node)
    neighbors.set(node.id, [])
  }
  const groupLinks = new Map()
  for (const edge of edges) {
    if (!byId.has(edge.source) || !byId.has(edge.target)) continue
    neighbors.get(edge.source).push({ id: edge.target, score: edge.similarity })
    neighbors.get(edge.target).push({ id: edge.source, score: edge.similarity })
    const a = groupOf.get(edge.source)
    const b = groupOf.get(edge.target)
    if (a === b) continue
    if (!groupLinks.has(a)) groupLinks.set(a, new Map())
    if (!groupLinks.has(b)) groupLinks.set(b, new Map())
    const strength = Math.max(groupLinks.get(a).get(b) || 0, edge.similarity)
    groupLinks.get(a).set(b, strength)
    groupLinks.get(b).set(a, strength)
  }
  for (const list of neighbors.values()) {
    list.sort((a, b) => b.score - a.score || a.id.localeCompare(b.id))
  }
  for (const [id, group] of groups) {
    if (!group.nodes.length) groups.delete(id)
  }
  return { byId, groups, groupOf, neighbors, groupLinks }
}

// Arrange topics along a continuous path, visiting the most closely linked remaining topic next.
function orderRegions(graph) {
  const { groups, groupLinks } = graph
  const remaining = [...groups.values()].filter(group => group.id !== UNGROUPED && group.id !== UNINDEXED)
  const order = []
  while (remaining.length) {
    const scores = groupLinks.get(order.at(-1)?.id)
    let best = 0
    if (scores) {
      for (let i = 1; i < remaining.length; i++) {
        if ((scores.get(remaining[i].id) || 0) > (scores.get(remaining[best].id) || 0)) best = i
      }
    }
    order.push(remaining.splice(best, 1)[0])
  }
  return order.concat([groups.get(UNGROUPED), groups.get(UNINDEXED)].filter(Boolean))
}

function orderedMembers(group) {
  const priority = new Map((group.highlights || []).map((id, i) => [id, i]))
  return [...group.nodes].sort((a, b) =>
    (priority.get(a.id) ?? Infinity) - (priority.get(b.id) ?? Infinity) ||
    nameOf(a).localeCompare(nameOf(b)) || a.id.localeCompare(b.id))
}

// Pre-spaced sites keep dots individually selectable. Place each screenshot near its
// strongest already placed neighbors. Positions stay stable when the cutoff changes.
function placeRegion(group, graph, region, focused) {
  const members = orderedMembers(group)
  const width = region.width - 38
  const columns = Math.max(1, Math.min(Math.floor(width / 28), Math.ceil(Math.sqrt(members.length * 1.6))))
  const rows = Math.ceil(members.length / columns)
  const spacing = Math.min(focused ? 62 : 36, width / columns)
  region.height = Math.max(focused ? 212 : 108, 64 + rows * spacing)
  const cx = region.width / 2
  const cy = (region.height + 22) / 2
  const sites = []
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < columns; col++) {
      sites.push({
        x: cx + (col - (columns - 1) / 2) * spacing + (row % 2 ? spacing * 0.13 : 0),
        y: cy + (row - (rows - 1) / 2) * spacing,
      })
    }
  }
  const placed = new Map()
  for (const member of members) {
    const nearby = graph.neighbors.get(member.id).filter(n => placed.has(n.id)).slice(0, 3)
    let x = cx, y = cy
    if (nearby.length) {
      let total = 0
      x = 0; y = 0
      for (const neighbor of nearby) {
        const weight = (neighbor.score - 0.6) ** 2
        const point = placed.get(neighbor.id)
        total += weight
        x += point.x * weight
        y += point.y * weight
      }
      x /= total; y /= total
    }
    let best = 0, distance = Infinity
    for (let i = 0; i < sites.length; i++) {
      const d = (sites[i].x - x) ** 2 + (sites[i].y - y) ** 2
      if (d < distance) { best = i; distance = d }
    }
    placed.set(member.id, sites.splice(best, 1)[0])
  }
  return placed
}

function layoutGraph(graph, width, focusedGroup) {
  const groups = focusedGroup ? [focusedGroup] : orderRegions(graph)
  const columns = Math.max(1, Math.min(groups.length, 4, Math.floor(width / 185)))
  const gap = 10
  const cell = (width - gap * (columns + 1)) / columns
  const regions = []
  const points = new Map()
  let y = gap
  for (let start = 0; start < groups.length; start += columns) {
    let rowHeight = 0
    const row = Math.floor(start / columns)
    for (let i = 0; i < columns && start + i < groups.length; i++) {
      const group = groups[start + i]
      const col = row % 2 ? columns - 1 - i : i
      const region = { group, x: gap + col * (cell + gap), y, width: cell }
      const positions = placeRegion(group, graph, region, Boolean(focusedGroup))
      for (const [id, point] of positions) {
        points.set(id, { x: region.x + point.x, y: y + point.y })
      }
      rowHeight = Math.max(rowHeight, region.height)
      regions.push(region)
    }
    y += rowHeight + gap
  }
  return { regions, points, height: y }
}

function visibleLinks(graph, focusedGroup, selectedId, matches, cutoff) {
  if (selectedId) return matches.map(match => [selectedId, match.id])
  if (!focusedGroup || focusedGroup.id === UNGROUPED || focusedGroup.id === UNINDEXED) return []
  const drawn = new Set()
  const lines = []
  for (const node of focusedGroup.nodes) {
    const strongest = graph.neighbors.get(node.id).find(n =>
      n.score >= cutoff && graph.groupOf.get(n.id) === focusedGroup.id)
    if (!strongest) continue
    const pair = [node.id, strongest.id].sort()
    const key = pair.join(':')
    if (!drawn.has(key)) { drawn.add(key); lines.push(pair) }
  }
  return lines
}

function TopicMembers({ group, onSelect }) {
  const versions = new Map()
  for (const node of group.nodes) {
    const key = node.representative_id || node.id
    if (!versions.has(key)) versions.set(key, [])
    versions.get(key).push(node)
  }
  const rendered = new Set()
  const groups = []
  for (const node of orderedMembers(group)) {
    const key = node.representative_id || node.id
    if (rendered.has(key)) continue
    rendered.add(key)
    const copies = versions.get(key)
    const main = copies.find(copy => copy.id === key) || node
    groups.push({ main, others: copies.filter(copy => copy.id !== main.id) })
  }
  return <ul className="map-members">{groups.map(({ main, others }) => (
    <li key={main.id}>
      <button type="button" onClick={() => onSelect(main.id)}>{nameOf(main)}</button>
      {others.length > 0 && <details>
        <summary>{others.length + 1} versions of this screenshot</summary>
        <ul>{others.map(other => <li key={other.id}><button type="button" onClick={() => onSelect(other.id)}>
          {other.filename || nameOf(other)}
        </button></li>)}</ul>
      </details>}
    </li>
  ))}</ul>
}

export default function LibraryMap({ data, initialTopicId, onOpenAsset }) {
  const [topicId, setTopicId] = useState(initialTopicId || '')
  const [assetId, setAssetId] = useState('')
  const [cutoff, setCutoff] = useState(MIN_SCORE)
  const [width, setWidth] = useState(700)
  const plotRef = useRef(null)
  const detailsRef = useRef(null)
  const labelId = useId()
  const graph = useMemo(() => indexGraph(data), [data])
  const topic = graph.groups.get(topicId)
  const selected = graph.byId.get(assetId)
  const layout = useMemo(() => layoutGraph(graph, width, topic), [graph, width, topic])
  const choices = useMemo(() => [...(topic?.nodes || data.nodes)].sort((a, b) =>
    nameOf(a).localeCompare(nameOf(b)) || a.id.localeCompare(b.id)), [data.nodes, topic])
  const matches = (graph.neighbors.get(assetId) || []).filter(n => n.score >= cutoff).slice(0, 5)
  const lines = visibleLinks(graph, topic, selected?.id, matches, cutoff)

  useEffect(() => {
    const plot = plotRef.current
    if (!plot) return
    const resize = () => setWidth(Math.max(200, plot.clientWidth))
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(plot)
    return () => observer.disconnect()
  }, [Boolean(data.nodes.length)])
  useEffect(() => {
    if (plotRef.current) plotRef.current.scrollTop = 0
  }, [topicId])

  function focusTopic(id) {
    setTopicId(id)
    setAssetId('')
  }
  function selectAsset(id) {
    if (id && topic && graph.groupOf.get(id) !== topic.id) setTopicId(graph.groupOf.get(id))
    setAssetId(id)
  }
  function revealDetailsOnPhone() {
    if (window.matchMedia('(max-width: 700px)').matches) {
      requestAnimationFrame(() => detailsRef.current?.scrollIntoView({ block: 'nearest' }))
    }
  }

  if (!data.nodes.length) return <div className="map-empty">Add a screenshot to see it on your library map.</div>
  return <section className="library-map" aria-label="Library map">
    <div className="map-controls">
      <label>Topic
        <select value={topic?.id || ''} onChange={event => focusTopic(event.target.value)}>
          <option value="">Entire library ({data.nodes.length})</option>
          {[...graph.groups.values()].map(g => <option key={g.id} value={g.id}>{g.title} ({g.nodes.length})</option>)}
        </select>
      </label>
      <label>Screenshot
        <select value={selected?.id || ''} onChange={event => selectAsset(event.target.value)}>
          <option value="">Select a screenshot</option>
          {choices.map(node => <option key={node.id} value={node.id}>{nameOf(node)}{node.filename && node.filename !== nameOf(node) ? ' · ' + node.filename : ''}</option>)}
        </select>
      </label>
      <div className="map-threshold">
        <label htmlFor={labelId}>Minimum similarity <output htmlFor={labelId}>{cutoff.toFixed(2)}</output></label>
        <input id={labelId} type="range" min={MIN_SCORE} max="1" step="0.01" value={cutoff}
          onChange={event => setCutoff(Number(event.target.value))} />
      </div>
    </div>

    <div className="map-workspace">
      <div className="map-figure">
        <div className="map-plot" ref={plotRef}>
          <svg viewBox={`0 0 ${width} ${layout.height}`} width={width} height={layout.height}
            aria-hidden="true" focusable="false">
            {layout.regions.map(({ group, x, y, width: w, height }) => (
              <g key={group.id} className="map-region" onClick={() => {
                focusTopic(group.id)
                revealDetailsOnPhone()
              }}>
                <rect x={x} y={y} width={w} height={height} rx="12" fill={group.color} fillOpacity=".055" stroke={group.color} strokeOpacity=".18"/>
                <title>{group.title} · {group.nodes.length} screenshots</title>
                <text x={x + 12} y={y + 22} fill={group.color}>{shortLabel(group.title, w - 49)}</text>
                <text x={x + w - 10} y={y + 22} textAnchor="end" fill={group.color} className="map-count">{group.nodes.length}</text>
              </g>
            ))}
            <g className="map-edges" pointerEvents="none">{lines.map(([a, b]) => {
              const p = layout.points.get(a), q = layout.points.get(b)
              if (!p || !q) return null
              return <line key={a + ':' + b} x1={p.x} y1={p.y} x2={q.x} y2={q.y} />
            })}</g>
            {[...layout.points].map(([id, point]) => {
              const node = graph.byId.get(id)
              const group = graph.groups.get(graph.groupOf.get(id))
              const isSelected = id === selected?.id
              const radius = isSelected ? 7 : 5.5
              return <g key={id} className="map-point" onClick={() => {
                selectAsset(id)
                revealDetailsOnPhone()
              }}>
                <title>{nameOf(node)} · {node.filename}</title>
                <circle cx={point.x} cy={point.y} r="13" fill="transparent"/>
                {isSelected && <circle cx={point.x} cy={point.y} r="10" fill="white" stroke="#182944" strokeWidth="2"/>}
                <circle cx={point.x} cy={point.y} r={radius} fill={group.color} stroke="white" strokeWidth="1.5"/>
              </g>
            })}
          </svg>
        </div>
        <p className="map-caption">Each dot is a screenshot. Topics and spacing reflect text similarity. Select a dot to see up to five matches at or above your chosen cutoff.</p>
      </div>
      <div className="map-details" ref={detailsRef} aria-label="Map details">
        {selected ? <>
          <button type="button" className="map-back" onClick={() => selectAsset('')}>← {topic ? 'Topic details' : 'Map overview'}</button>
          <h3>{nameOf(selected)}</h3>
          {selected.filename && selected.filename !== nameOf(selected) && <small>{selected.filename}</small>}
          {selected.excerpt && <p>{selected.excerpt}</p>}
          <button type="button" className="map-open" onClick={() => onOpenAsset(selected.id)}>Open original screenshot</button>
          <UseIdea sources={[selected]} goalId={selected.goal_id} />
          <h4>Closest in your library</h4>
          {matches.length ? <ol className="map-matches">{matches.map(match => <li key={match.id}>
            <button type="button" onClick={() => selectAsset(match.id)}>
              <span>{nameOf(graph.byId.get(match.id))}</span><strong>{match.score.toFixed(3)}</strong>
            </button>
          </li>)}</ol> : <p>{selected.indexed === false ? 'This screenshot has no usable text embedding yet.' : 'No matches at this cutoff.'}</p>}
        </> : topic ? <>
          <button type="button" className="map-back" onClick={() => focusTopic('')}>← Entire library</button>
          <h3>{topic.title}</h3>
          {topic.summary && <p>{topic.summary}</p>}
          <h4>Screenshots to explore</h4>
          <TopicMembers group={topic} onSelect={selectAsset} />
        </> : <>
          <h3>Explore your library</h3>
          <p>Select a topic to focus its screenshots or choose a dot to read the matching excerpt.</p>
          <ul className="map-topic-list">{[...graph.groups.values()].map(group => <li key={group.id}>
            <button type="button" onClick={() => focusTopic(group.id)}>
              <span className="map-swatch" style={{ background: group.color }} aria-hidden="true"/>
              <span>{group.title}</span><strong>{group.nodes.length}</strong>
            </button>
          </li>)}</ul>
        </>}
      </div>
    </div>
  </section>
}
