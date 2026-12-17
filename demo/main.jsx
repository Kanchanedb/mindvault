import { useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import LibraryMap from '../next/web/src/LibraryMap'
import graph from './graph.json'
import './demo.css'

function Demo() {
  const dialog = useRef(null)
  const [slide, setSlide] = useState(null)

  function openSample(id) {
    setSlide(graph.nodes.find(item => item.id === id))
    dialog.current.showModal()
  }

  return <main>
    <header>
      <div className="kicker">MindVault · Library map demo</div>
      <h1>Three captures, two highlights</h1>
      <p>Expand the two versions of the slide, then select <b>Survey methods</b>.
        Raise the cutoff to <b>0.80</b> to see which connection remains.</p>
    </header>
    <LibraryMap data={graph} initialTopicId={graph.topics[0].id} onOpenAsset={openSample} />
    <footer>
      Fictional sample with preset similarity scores. A fourth capture is waiting for an index.
      <nav aria-label="More about this example">
        <a href="https://kanchan-mohitey.kanchan-mohitey.chatgpt.site/build-in-public/mindvault/">← MindVault case study</a>
        <a href="https://github.com/Kanchanedb/mindvault/blob/main/docs/case-study.md#08">Map decision, code and tests on GitHub →</a>
      </nav>
    </footer>
    <dialog ref={dialog} aria-labelledby="sample-name">
      <div className="kicker">Reconstructed sample · {slide?.filename}</div>
      <h2 id="sample-name">{slide?.title}</h2>
      <p>{slide?.excerpt}</p>
      <form method="dialog"><button>Back to map</button></form>
    </dialog>
  </main>
}

createRoot(document.getElementById('root')).render(<Demo />)
