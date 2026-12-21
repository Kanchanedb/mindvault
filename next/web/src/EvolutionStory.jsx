import { useRef, useState } from 'react'
import overview from '../../../assets/product-journey.png'
import EvolutionArt from './EvolutionArt'

const chapters = [
  { name: 'Overview', image: overview, file: 'product-journey.png',
    alt: 'A saved rice recipe becomes a searchable source, a cited answer and an experiment. The cook records how the rice turned out.',
    story: 'Follow a fictional rice recipe from screenshot to Sunday dinner. Check the answer against the original, try the idea and keep a record of what worked.' },
  { name: 'Capture', kind: 'capture',
    alt: 'Tesseract reads “Simmer for 15 min” from the screenshot. A separate note says “Try this on Sunday”.',
    story: 'OCR reads the words. Optional local vision describes what’s in the image. A bowl of rice can suggest Recipes even when the screenshot has no readable text.' },
  { name: 'Index', kind: 'index',
    alt: 'PostgreSQL finds matches by words and meaning. MindVault combines the rankings into one list of screenshots.',
    story: 'Search combines words and meaning. If local vision described the bowl, “bowl of rice” can find the screenshot even if the recipe never mentions a bowl. The result labels the visual match separately.' },
  { name: 'Connect', kind: 'graph',
    alt: 'The rice recipe belongs to Recipes and links to the Meal prep goal. Dashed lines mark possible connections to other saved meals.',
    story: 'A single suggested pair grew into a topic map. You choose a goal link. MindVault can surface other screenshots through similar text, even if you never filed them together.' },
  { name: 'Ask', kind: 'answer',
    alt: 'The question “How long should the rice simmer?” leads to a highlighted recipe passage and the cited answer “15 min [1]”.',
    story: 'A visual clue can help Ask find the recipe. The cooking time still needs a passage from the screenshot. Without supporting text, Ask can show a possible image for you to check without citing it.' },
  { name: 'Learn', kind: 'feedback',
    alt: 'Useful and Applied affect reminders. Confirming Recipes gives the category matcher an example for future suggestions.',
    story: 'Your corrections help MindVault recognize similar screenshots. Marking a reminder Applied tells MindVault that you used the idea. How did it turn out?' },
  { name: 'Apply', kind: 'robot', page: 'actions', link: 'Open Actions',
    alt: '“Use this answer” turns the cited 15-minute simmer time into an experiment with a Sunday review date.',
    story: 'You can turn a screenshot or a cited answer into a task, decision, draft or experiment. Set a review date and the plan comes back in your briefing.' },
  { name: 'Track', kind: 'search', page: 'analytics', link: 'Open Analytics',
    alt: 'A Sunday review asks how the experiment went. The cook chooses Worked and writes that the rice came out fluffy.',
    story: 'You can mark an action done, then record the result when you know it. Knowledge impact shows your outcomes. You choose whether each result should influence suggestions.' },
]

export default function EvolutionStory({ onHistory, onTry }) {
  const [current, setCurrent] = useState(0)
  const modal = useRef(null)
  const slide = chapters[current]

  function keys(event) {
    if (event.altKey || event.metaKey || event.ctrlKey) return
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      setCurrent(i => Math.max(0, Math.min(chapters.length - 1, i + (event.key === 'ArrowLeft' ? -1 : 1))))
    }
  }

  const navigation = <div className="story-paging">
    <button disabled={!current} onClick={() => setCurrent(current - 1)} aria-label="Previous slide">←</button>
    <span aria-live="polite">{current + 1} / {chapters.length}</span>
    <button disabled={current === chapters.length - 1} onClick={() => setCurrent(current + 1)} aria-label="Next slide">→</button>
  </div>

  const example = slide.kind && <figure className="story-example" aria-live="polite">
    <EvolutionArt kind={slide.kind} />
    <figcaption><strong>{slide.name}</strong>{slide.alt}</figcaption>
  </figure>

  return <section aria-label="Illustrated product history" className="evo-story" onKeyDown={keys}>
    <div className="story-steps" role="group" aria-label="Choose a chapter">
      {chapters.map(({ name }, i) =>
        <button key={name} aria-pressed={current === i} onClick={() => setCurrent(i)}>
          {i > 0 && <b aria-hidden="true">{i}</b>}{name}
        </button>)}
    </div>
    {example || <button className="story-art" aria-label={'Enlarge illustration. ' + slide.alt} onClick={() => modal.current.showModal()}>
      <img src={slide.image} alt={slide.alt} />
    </button>}
    <div className="story-tools">
      {navigation}
      {slide.image && <>
        <button className="story-zoom" onClick={() => modal.current.showModal()}>Enlarge</button>
        <a href={slide.image} download={slide.file}>Save image ↓</a>
      </>}
      {slide.page ? <a href={'#' + slide.page}>{slide.link} →</a>
        : <button onClick={() => onTry(slide.name === 'Ask' ? 'Ask' : 'Search')}>Try it live ↓</button>}
    </div>
    <div className="story-note" aria-live="polite">
      <p><strong>{slide.kind ? 'What changed' : 'The story so far'}</strong> {slide.story}</p>
      <button onClick={() => onHistory(slide.kind ? slide.name : '')}>
        {slide.kind ? 'See decision' : 'All decisions'} ↓
      </button>
    </div>
    <dialog ref={modal} className="story-dialog" aria-label="Illustrated story" onClick={e => {
      if (e.target === modal.current) modal.current.close()
    }}>
      <div className="story-tools">
        {navigation}
        {slide.image && <a href={slide.image} target="_blank" rel="noreferrer">Full size ↗</a>}
        <button onClick={() => modal.current.close()}>Close</button>
      </div>
      {example || <img src={slide.image} alt={slide.alt} />}
    </dialog>
  </section>
}
