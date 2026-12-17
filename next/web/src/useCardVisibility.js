import { useEffect, useRef } from 'react'

// Start a reminder only after the card stayed in view in an active tab.
export function useCardVisibility(id, onShown) {
  const card = useRef(null)
  const callback = useRef(onShown)
  useEffect(() => { callback.current = onShown }, [onShown])

  useEffect(() => {
    if (!id || !card.current || typeof IntersectionObserver === 'undefined') return
    let timer
    let visible = false
    let done = false

    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.intersectionRatio >= 0.4
      schedule()
    }, { threshold: 0.4 })

    function stop() {
      done = true
      clearTimeout(timer)
      observer.disconnect()
      document.removeEventListener('visibilitychange', schedule)
    }

    function schedule() {
      clearTimeout(timer)
      if (done || !visible || document.visibilityState !== 'visible') return
      timer = setTimeout(() => {
        stop()
        callback.current(id)
      }, 700)
    }

    observer.observe(card.current)
    document.addEventListener('visibilitychange', schedule)
    return stop
  }, [id])
  return card
}
