// @vitest-environment jsdom
import {afterEach, expect, it} from 'vitest'
import {cleanup, fireEvent, render} from '@testing-library/react'
import {RemoteImage} from './RemoteImage'

afterEach(cleanup)

it('shows loading for a new source and finishes on the load event', () => {
  const view = render(<RemoteImage src="https://example.test/one.webp" alt="ship"/>)
  expect(view.container.firstElementChild?.getAttribute('data-image-state')).toBe('loading')
  fireEvent.load(view.getByAltText('ship'))
  expect(view.container.firstElementChild?.getAttribute('data-image-state')).toBe('loaded')
  view.rerender(<RemoteImage src="https://example.test/two.webp" alt="ship"/>)
  expect(view.container.firstElementChild?.getAttribute('data-image-state')).toBe('loading')
  expect(view.getByAltText('ship').getAttribute('src')).toBe('https://example.test/two.webp')
})

it('loads the fallback after failure and ends loading if the fallback also fails', () => {
  const view = render(<RemoteImage src="https://example.test/missing.webp" fallbackSrc="./unknown.webp" alt="ship"/>)
  fireEvent.error(view.getByAltText('ship'))
  expect(view.getByAltText('ship').getAttribute('src')).toBe('./unknown.webp')
  fireEvent.load(view.getByAltText('ship'))
  expect(view.container.firstElementChild?.getAttribute('data-image-state')).toBe('loaded')
  fireEvent.error(view.getByAltText('ship'))
  expect(view.container.firstElementChild?.getAttribute('data-image-state')).toBe('error')
  expect(view.container.firstElementChild?.getAttribute('aria-busy')).toBe('false')
})

it('keeps bundled interface icons as ordinary images', () => {
  const view = render(<RemoteImage src="./rarity/UR.webp" alt="UR"/>)
  expect(view.container.firstElementChild?.tagName).toBe('IMG')
  expect(view.container.querySelector('.remote-image')).toBeNull()
})
