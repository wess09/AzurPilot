// @vitest-environment jsdom
import {act, cleanup, fireEvent, render} from '@testing-library/react'
import {afterEach, expect, it, vi} from 'vitest'
import {MonitorPanel} from './MonitorPanel'

const {enabled, listen} = vi.hoisted(() => ({
  enabled: vi.fn(),
  listen: vi.fn((_receive: (frame: unknown) => void) => vi.fn()),
}))
vi.mock('../app/context', () => ({useApp: () => ({setPreviewEnabled: enabled, ui: (key: string) => key})}))
vi.mock('../api/client', () => ({api: {onEvent: listen}}))
vi.mock('./LogPanel', () => ({LogPanel: () => null}))

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('keeps one JPEG URL, pauses hidden previews and releases the last frame', () => {
  const create = vi.fn().mockReturnValueOnce('blob:one').mockReturnValueOnce('blob:two').mockReturnValueOnce('blob:three')
  const revoke = vi.fn()
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = create
    static revokeObjectURL = revoke
  })
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
  const {container, getByRole} = render(<MonitorPanel instance="demo"/>)
  expect(listen).not.toHaveBeenCalled()
  fireEvent.click(getByRole('tab', {name: 'monitor.preview'}))
  const receive = listen.mock.calls[0]![0]
  const send = (instance = 'demo') => act(() => receive({topic: 'preview', data: {instance, image: 'data:image/jpeg;base64,/9j/2Q=='}}))
  send('other')
  expect(create).not.toHaveBeenCalled()
  send()
  expect(create.mock.calls[0]?.[0]).toMatchObject({type: 'image/jpeg', size: 4})
  expect(container.querySelector('img')?.getAttribute('src')).toBe('blob:one')
  expect(container.querySelector('a[download]')?.getAttribute('href')).toBe('blob:one')
  send()
  expect(revoke).toHaveBeenCalledWith('blob:one')
  hidden.mockReturnValue(true)
  fireEvent(document, new Event('visibilitychange'))
  expect(enabled).toHaveBeenLastCalledWith(false)
  expect(revoke).toHaveBeenCalledWith('blob:two')
  send()
  expect(create).toHaveBeenCalledTimes(2)
  hidden.mockReturnValue(false)
  fireEvent(document, new Event('visibilitychange'))
  expect(enabled).toHaveBeenLastCalledWith(true)
  send()
  fireEvent.click(getByRole('tab', {name: 'monitor.logs'}))
  expect(revoke).toHaveBeenCalledWith('blob:three')
  expect(container.querySelector('img')).toBeNull()
  expect(listen.mock.results[0]?.value).toHaveBeenCalledOnce()
})
