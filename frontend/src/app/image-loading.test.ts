// @vitest-environment jsdom
/** @fileoverview 全局图片加载生命周期：普通图片保留占位与淡入，实时预览图跳过该机制。 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { installImageLoading } from './image-loading'

describe('图片加载生命周期', () => {
  let root: HTMLElement
  let dispose: () => void
  let animate: ReturnType<typeof vi.fn>
  const flush = () => new Promise(resolve => setTimeout(resolve, 0))

  beforeEach(() => {
    root = document.createElement('div')
    document.body.appendChild(root)
    animate = vi.fn(() => ({ cancel: vi.fn() }))
    Object.defineProperty(Element.prototype, 'animate', { configurable: true, writable: true, value: animate })
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    })
    dispose = installImageLoading(root)
  })

  afterEach(() => {
    dispose()
    root.remove()
    Reflect.deleteProperty(Element.prototype, 'animate')
    Reflect.deleteProperty(window, 'matchMedia')
  })

  it('普通图片加载期间隐藏，加载完成后淡入', async () => {
    const image = document.createElement('img')
    image.src = 'https://example.test/icon.webp'
    root.appendChild(image)
    await flush()
    expect(image.dataset.imageState).toBe('loading')

    image.dispatchEvent(new Event('load'))
    expect(image.dataset.imageState).toBe('loaded')
    expect(animate).toHaveBeenCalledTimes(1)
  })

  it('实时预览图换源时不进入加载态，也不播放淡入', async () => {
    const image = document.createElement('img')
    image.dataset.imageLoading = 'skip'
    image.src = 'data:image/jpeg;base64,first'
    root.appendChild(image)
    await flush()
    expect(image.dataset.imageState).toBeUndefined()

    image.src = 'data:image/jpeg;base64,second'
    await flush()
    image.dispatchEvent(new Event('load'))
    expect(image.dataset.imageState).toBeUndefined()
    expect(animate).not.toHaveBeenCalled()
  })
})
