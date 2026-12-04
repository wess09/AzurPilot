// @vitest-environment jsdom
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {act, cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react'
import {MemoryRouter, Route, Routes} from 'react-router-dom'
import {api} from '../api/client'
import {translateUi} from '../i18n'
import {FleetAnalysis} from './FleetAnalysis'

vi.mock('../api/client', () => ({api: {request: vi.fn()}}))
vi.mock('../app/context', () => ({useConnection: () => 'ready', useApp: () => ({ui: (key: Parameters<typeof translateUi>[1]) => translateUi('zh-CN', key), t: (key: string) => key, instances: [], notify: vi.fn()})}))
// 四个子页全部换成带标记的桩：断言只看「哪个标记挂在文档里」，子页自身的渲染不在本文件职责内。
vi.mock('./MindCalculator', () => ({MindCalculator: () => <p>mind content</p>}))
vi.mock('./FleetTechnology', () => ({FleetTechnology: () => <p>technology content</p>}))
vi.mock('./FleetLedger', () => ({FleetLedger: ({reportError}: {reportError?: string}) => reportError ? <div role="alert">{reportError}</div> : <p>data content</p>}))
vi.mock('./FleetInfoPage', () => ({FleetInfoPage: () => <p>info content</p>}))
vi.mock('./FleetRotation', () => ({FleetRotation: () => <p>rotation content</p>}))
vi.mock('./FleetTraining', () => ({FleetTraining: () => <p>training content</p>}))
vi.mock('./FleetEquipment', () => ({FleetEquipment: () => <p>equipment content</p>}))
vi.mock('./ScanUpdate', () => ({ScanUpdate: () => <p>scan content</p>}))
const tabs = ['data', 'technology', 'mind'] as const
function page(tab: string) {
  return render(<MemoryRouter initialEntries={[`/i/test/task/FleetAnalysis${tab ? `?tab=${tab}` : ''}`]}><Routes><Route path="/i/:instance/task/FleetAnalysis" element={<FleetAnalysis/>}/></Routes></MemoryRouter>)
}
// api.request 默认挂起：未显式 mock 的用例页面应停在加载态，防止跑进后续分支。
beforeEach(() => {localStorage.clear(); vi.mocked(api.request).mockReset().mockReturnValue(new Promise(() => {}))})
afterEach(() => {cleanup(); vi.useRealTimers()})

describe('ship data navigation', () => {
  it.each(['info', 'rotation', 'training', 'equipment', 'technology', 'mind', 'data'])('combines %s with every fleet category in one page', tab => {
    render(<MemoryRouter initialEntries={[`/i/test/fleet?tab=${tab}`]}><Routes><Route path="/i/:instance/fleet" element={<FleetAnalysis unified/>}/></Routes></MemoryRouter>)
    expect(screen.getAllByRole('tab')).toHaveLength(7)
    expect(screen.getByRole('tabpanel').textContent).toBe(`${tab} content`)
    expect(screen.getByRole('heading', {name: 'Menu.FleetManagement.name'})).toBeTruthy()
  })

  it('opens ship scanning as its own task without analysis tabs', async () => {
    vi.mocked(api.request).mockResolvedValue({} as never)
    render(<MemoryRouter initialEntries={['/i/test/task/DockScan']}><Routes><Route path="/i/:instance/task/DockScan" element={<FleetAnalysis scanOnly/>}/></Routes></MemoryRouter>)
    await waitFor(() => expect(screen.getByText('scan content')).toBeTruthy())
    expect(screen.queryByRole('tab')).toBeNull()
    expect(screen.getByText('Task.DockScan.name')).toBeTruthy()
  })

  it.each(tabs)('mounts only the active %s page and requests its dock snapshot', tab => {
    page(tab)
    expect(screen.getAllByRole('tab')).toHaveLength(3)
    expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['舰队科技', '养成计算', '我的舰船'])
    const panel = screen.getByRole('tabpanel')
    expect(panel.textContent).toBe(`${tab} content`)
    const selected = screen.getByRole('tab', {selected: true})
    expect(panel.getAttribute('aria-labelledby')).toBe(selected.id)
    for (const other of tabs.filter(value => value !== tab)) expect(screen.queryByText(`${other} content`)).toBeNull()
    expect(api.request).toHaveBeenCalledExactlyOnceWith('dock.report', {instance: 'test'})
  })

  it('switches tabs on click and unmounts the previous page', () => {
    page('data')
    fireEvent.mouseDown(screen.getByRole('tab', {name: translateUi('zh-CN', 'analysis.technology')}), {button: 0})
    expect(screen.getByRole('tabpanel').textContent).toBe('technology content')
    expect(screen.queryByText('data content')).toBeNull()
    expect(screen.getByRole('tab', {selected: true}).textContent).toBe(translateUi('zh-CN', 'analysis.technology'))
    expect(api.request).toHaveBeenCalledTimes(1)
  })

  it('renders dock load failures from the request effect', async () => {
    vi.mocked(api.request).mockRejectedValueOnce(new Error('dock unavailable'))
    page('data')
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('dock unavailable'))
  })

  it('restores the last page but still honors an explicit tab link', () => {
    const first = page('mind')
    first.unmount()
    const second = page('')
    expect(screen.getByRole('tabpanel').textContent).toBe('mind content')
    second.unmount()
    page('data')
    expect(screen.getByRole('tabpanel').textContent).toBe('data content')
  })

  it('does not render reload button on technology, mind, or data tabs', async () => {
    vi.mocked(api.request).mockResolvedValue({} as never)
    for (const tab of ['technology', 'mind', 'data']) {
      page(tab)
      expect(screen.queryByRole('button', {name: translateUi('zh-CN', 'mind.reload')})).toBeNull()
      cleanup()
    }
  })

  it('does not poll the snapshot in the background', async () => {
    vi.useFakeTimers()
    vi.mocked(api.request).mockResolvedValue({} as never)
    page('data')
    await act(async () => {vi.advanceTimersByTime(15000)})
    expect(api.request).toHaveBeenCalledExactlyOnceWith('dock.report', {instance: 'test'})
  })
})
