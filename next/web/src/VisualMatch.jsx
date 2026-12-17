import './VisualMatch.css'

const methods = { terms: 'words', similarity: 'meaning', both: 'words and meaning' }

export function VisualMatch({ match }) {
  if (!match) return null
  const { description, titles, topics, method } = match
  return <div className="visual-match">
    <strong>Visual match · {methods[method]}</strong>
    <span>Local AI interpretation · Check the original</span>
    {description && <span className="visual-description">{description}</span>}
    {titles?.length > 0 && <span><b>Possible titles</b> · {titles.join(' · ')}</span>}
    {topics?.length > 0 && <span><b>Topics</b> · {topics.join(' · ')}</span>}
  </div>
}

export function PossibleImages({ matches, onOpen }) {
  if (!matches?.length) return null
  return <div className="possible-images">
    <strong>Possible images · Uncited</strong>
    <span>These visual clues may help you find the screenshot. They can’t verify an answer.</span>
    {matches.map(item => {
      const title = item.title || item.original_name
      return <div key={item.id}>
        <button type="button" onClick={() => onOpen({ id: item.id, title })}>
          <img src={`/api/assets/${item.id}/image`} loading="lazy" alt="" />
          <span>{title}<br />Open original ↗</span>
        </button>
        <VisualMatch match={item.visual_match} />
      </div>
    })}
  </div>
}
