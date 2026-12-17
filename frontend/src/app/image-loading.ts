/** One loading lifecycle for local, remote and injected Markdown images, without changing layout. */
export function installImageLoading(root: HTMLElement) {
  const sources = new WeakMap<HTMLImageElement, string>()
  const reveals = new WeakMap<HTMLImageElement, Animation>()
  const animations = new Set<Animation>()
  const motion = matchMedia('(prefers-reduced-motion: reduce)')
  // 实时截图由自己逐帧换源，跳过全局的加载隐藏与淡入，避免每帧先透明再出现。
  const skipsLoading = (image: HTMLImageElement) => image.dataset.imageLoading === 'skip'

  const prepare = (image: HTMLImageElement) => {
    const source = [image.getAttribute('src'), image.srcset, image.currentSrc].join('|')
    if (sources.get(image) === source) return
    sources.set(image, source)
    image.dataset.imageState = 'loading'
    // Cancel only our reveal animation when the same element receives a new source.
    reveals.get(image)?.cancel()
  }
  const reveal = (image: HTMLImageElement) => {
    if (skipsLoading(image)) return
    prepare(image)
    if (image.dataset.imageState === 'loaded') return
    image.dataset.imageState = 'loaded'
    if (motion.matches) return
    const style = getComputedStyle(image)
    const duration = style.getPropertyValue('--dur-1').trim() || '240ms'
    const animation = image.animate([{opacity: 0}, {opacity: style.opacity}], {
      duration: parseFloat(duration) * (duration.endsWith('ms') ? 1 : 1000),
      easing: style.getPropertyValue('--ease-decelerate').trim() || 'ease-out',
    })
    reveals.set(image, animation)
    animations.add(animation)
    animation.onfinish = animation.oncancel = () => {animations.delete(animation)}
  }
  const watch = (image: HTMLImageElement) => {
    if (skipsLoading(image)) return
    prepare(image)
    // Cached images may finish before insertion, so they need no subsequent load event.
    if (image.complete && image.naturalWidth > 0) reveal(image)
  }
  const scan = (node: Node) => {
    if (node instanceof HTMLImageElement) watch(node)
    if (node instanceof Element) node.querySelectorAll('img').forEach(watch)
  }
  const onLoad = (event: Event) => {
    if (event.target instanceof HTMLImageElement) reveal(event.target)
  }
  const onError = (event: Event) => {
    if (event.target instanceof HTMLImageElement) {
      if (skipsLoading(event.target)) return
      prepare(event.target)
      event.target.dataset.imageState = 'error'
    }
  }
  const reduceMotion = () => {if (motion.matches) animations.forEach(animation => animation.cancel())}
  root.addEventListener('load', onLoad, true)
  root.addEventListener('error', onError, true)
  motion.addEventListener('change', reduceMotion)
  const observer = new MutationObserver(records => {
    for (const record of records) {
      if (record.type === 'attributes' && record.target instanceof HTMLImageElement) watch(record.target)
      else record.addedNodes.forEach(scan)
    }
  })
  observer.observe(root, {subtree: true, childList: true, attributes: true, attributeFilter: ['src', 'srcset']})
  scan(root)
  return () => {
    observer.disconnect()
    root.removeEventListener('load', onLoad, true)
    root.removeEventListener('error', onError, true)
    motion.removeEventListener('change', reduceMotion)
    animations.forEach(animation => animation.cancel())
  }
}
