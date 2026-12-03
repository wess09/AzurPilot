import {useCallback, useState} from 'react'

const waiting = new WeakMap<Element, () => void>()
let observer: IntersectionObserver | undefined

/** One observer for mounted cards; no prefetch margin, and loaded artwork stays available. */
export function useVisibleImage() {
  const [visible, setVisible] = useState(false)
  const ref = useCallback((element: HTMLElement | null) => {
    if (!element || visible) return
    observer ??= new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting && entry.intersectionRect.width > 0 && entry.intersectionRect.height > 0) {
        waiting.get(entry.target)?.()
        waiting.delete(entry.target)
        observer!.unobserve(entry.target)
      }
    })
    waiting.set(element, () => setVisible(true))
    observer.observe(element)
    return () => {observer!.unobserve(element); waiting.delete(element)}
  }, [visible])
  return {ref, visible}
}
