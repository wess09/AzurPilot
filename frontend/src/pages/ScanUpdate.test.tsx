// @vitest-environment jsdom
/**
 * @fileoverview 扫描更新页的导入导出测试：清单与截图分别走 mind.import/mind.recognize，导出失败时不下载、不改已保存数据。
 */
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react'
import {api} from '../api/client'
import type {DockReport} from '../api/types'
import {translateUi} from '../i18n'
import {ScanUpdate} from './ScanUpdate'

// api 整体 mock：用例只关心请求参数与回调时序，不连真实后端。
vi.mock('../api/client', () => ({api: {request: vi.fn()}}))
// vi.mock 的工厂执行早于本模块体，connection 必须用 vi.hoisted 声明才能在工厂里引用；用例改 value 模拟断线。
const connection = vi.hoisted(() => ({value: 'ready', hasInstance: false}))
// 界面语言与实例列表可由用例改写：舰名显示与地区限制测试使用
const app = vi.hoisted(() => ({language: 'zh-CN', instances: [] as {name: string; status: string; region?: string | null}[]}))
vi.mock('../app/context', () => ({useConnection: () => connection.value, useApp: () => ({
  ui: (key: Parameters<typeof translateUi>[1]) => translateUi('zh-CN', key), language: app.language, instances: app.instances.length ? app.instances : connection.hasInstance ? [{name: 'test', status: 'inactive', region: 'cn'}] : [], notify: vi.fn(),
})}))

const report: DockReport = {instance: 'test', revision: 'r1', updated_at: '', min_level: 1, max_level: 125,
  ships: [], complete: false, review_count: 0, source: 'empty', pending_revision: null, pending_changes: []}
const onReport = vi.fn(), onBusy = vi.fn()
function page(value: DockReport | undefined, locked = false) {
  return render(<ScanUpdate instance="test" report={value} locked={locked} onReport={onReport} onBusy={onBusy}/>)
}
beforeEach(() => {
  localStorage.clear(); connection.value = 'ready'; connection.hasInstance = false; app.language = 'zh-CN'; app.instances = []; vi.clearAllMocks()
  vi.mocked(api.request).mockReset()
})
afterEach(() => {cleanup(); vi.restoreAllMocks()})

it('saves the selected scan passes before starting DockScan', async () => {
  connection.hasInstance = true
  vi.mocked(api.request).mockResolvedValueOnce({...report, scan_attributes: false}).mockResolvedValueOnce({} as never)
  page(report)
  const attributes = screen.getByRole('checkbox', {name: '扫描基础属性'})
  const skills = screen.getByRole('checkbox', {name: '扫描技能等级'})
  expect(attributes.getAttribute('aria-checked')).toBe('true')
  expect(skills.getAttribute('aria-checked')).toBe('true')
  fireEvent.click(attributes)
  fireEvent.click(screen.getByRole('button', {name: translateUi('zh-CN', 'analysis.scan')}))
  await waitFor(() => expect(api.request).toHaveBeenCalledTimes(2))
  expect(api.request).toHaveBeenNthCalledWith(1, 'dock.configure', {instance: 'test', min_level: 1, max_level: 125, scan_attributes: false})
  expect(api.request).toHaveBeenNthCalledWith(2, 'tasks.run', {instance: 'test', task: 'DockScan'})
})

it('starts an overwrite of the full dock with pending ship differences', async () => {
  connection.hasInstance = true
  localStorage.setItem('azurpilot.fleet-view.v1.test.scan.min', JSON.stringify('95'))
  const pending: DockReport = {...report, pending_revision: 'pending', pending_changes: [{
    id: 'ship:1', kind: 'ship', operation: 'remove', ship_id: 1, group_type: 10117,
    name: '拉菲', before: null, after: null, fields: [], candidates: [],
  }]}
  vi.mocked(api.request).mockResolvedValueOnce({...pending, overwrite_scan: true}).mockResolvedValueOnce({} as never)
  page(pending)
  const start = screen.getByRole<HTMLButtonElement>('button', {name: '扫描船坞'})
  const overwrite = screen.getByRole('checkbox', {name: '覆盖扫描'})
  const minimum = screen.getByRole<HTMLInputElement>('spinbutton', {name: translateUi('zh-CN', 'mind.minLevel')})
  expect(overwrite.getAttribute('aria-checked')).toBe('false')
  expect(minimum.value).toBe('95')
  expect(start.disabled).toBe(true)
  fireEvent.click(overwrite)
  expect(minimum.value).toBe('1')
  expect(start.disabled).toBe(false)
  fireEvent.click(start)
  await waitFor(() => expect(api.request).toHaveBeenCalledTimes(2))
  expect(api.request).toHaveBeenNthCalledWith(1, 'dock.configure', {instance: 'test', min_level: 1, max_level: 125, overwrite_scan: true})
  expect(api.request).toHaveBeenNthCalledWith(2, 'tasks.run', {instance: 'test', task: 'DockScan'})
})

describe('ship imports', () => {
  it.each([
    {label: '导入舰船清单', accept: '.json,.csv,.xlsx', filename: 'ships.json', method: 'mind.import'},
    {label: '导入船坞截图', accept: 'image/*', filename: 'dock.png', method: 'mind.recognize'},
  ])('opens and stages $label', async ({label, accept, filename, method}) => {
    const view = page(report)
    const input = view.container.querySelector<HTMLInputElement>(`input[type="file"][accept="${accept}"]`)!
    // 桩掉 input.click：jsdom 打不开文件选择框，这里只断言「点击确实触发了打开」。
    const click = vi.spyOn(input, 'click').mockImplementation(() => {})
    vi.mocked(api.request).mockResolvedValueOnce({ships: []} as never).mockResolvedValueOnce(report)
    const button = screen.getByRole<HTMLButtonElement>('button', {name: label})
    expect(button.dataset.slot).toBe('button')
    fireEvent.click(button)
    expect(click).toHaveBeenCalledOnce()
    fireEvent.change(input, {target: {files: [new File(['test'], filename)]}})
    await waitFor(() => expect(onReport).toHaveBeenCalledExactlyOnceWith(report))
    expect(api.request).toHaveBeenNthCalledWith(1, method, {instance: 'test', filename, content: 'dGVzdA=='})
    expect(api.request).toHaveBeenNthCalledWith(2, 'dock.stageImport', {instance: 'test', revision: 'r1', ships: []})
    expect(onBusy.mock.calls).toEqual([[true], [false]])
  })

  it('disables both import buttons while data is unavailable, locked, or pending review', () => {
    const view = page(undefined)
    const buttons = () => ['导入舰船清单', '导入船坞截图'].map(name => screen.getByRole<HTMLButtonElement>('button', {name}))
    expect(buttons().every(button => button.disabled)).toBe(true)
    view.rerender(<ScanUpdate instance="test" report={report} locked onReport={onReport} onBusy={onBusy}/>)
    expect(buttons().every(button => button.disabled)).toBe(true)
    const pending = {...report, pending_changes: [{id: 'pending', operation: 'add', kind: 'ship', ship_id: null, group_type: null, name: '', before: null, after: null, fields: [], candidates: []}] as DockReport['pending_changes']}
    view.rerender(<ScanUpdate instance="test" report={pending} locked={false} onReport={onReport} onBusy={onBusy}/>)
    expect(buttons().every(button => button.disabled)).toBe(true)
  })
})

describe('ship JSON export', () => {
  it('disables export before data loads, while locked, and while disconnected', () => {
    const view = page(undefined)
    expect(screen.getByRole<HTMLButtonElement>('button', {name: '导出舰船 JSON'}).disabled).toBe(true)
    view.rerender(<ScanUpdate instance="test" report={report} locked onReport={onReport} onBusy={onBusy}/>)
    expect(screen.getByRole<HTMLButtonElement>('button', {name: '导出舰船 JSON'}).disabled).toBe(true)
    connection.value = 'closed'
    view.rerender(<ScanUpdate instance="test" report={report} locked={false} onReport={onReport} onBusy={onBusy}/>)
    expect(screen.getByRole<HTMLButtonElement>('button', {name: '导出舰船 JSON'}).disabled).toBe(true)
    expect(api.request).not.toHaveBeenCalled()
  })

  it('reports a failed refresh without downloading or changing saved data', async () => {
    // 桩掉 a.click：导出成功会真触发下载，本用例要断言失败路径从未调用它。
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    vi.mocked(api.request).mockRejectedValueOnce(new Error('export unavailable'))
    page(report)
    fireEvent.click(screen.getByRole('button', {name: '导出舰船 JSON'}))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('export unavailable'))
    expect(api.request).toHaveBeenCalledExactlyOnceWith('dock.report', {instance: 'test'})
    expect(click).not.toHaveBeenCalled()
    expect(onReport).not.toHaveBeenCalled()
    expect(onBusy.mock.calls).toEqual([[true], [false]])
  })
})

describe('ship JSON export: names and save location', () => {
  const named = {...report, ships: [{id: 1, name: '贝尔法斯特·改', group_type: 20212, level: 125, rarity: 'UR', base_rarity: 'SSR',
    extra_exp: null, review: false, source: 'scan', names: {cn: '贝尔法斯特·改', en: 'Belfast (Retrofit)'}}]} as DockReport
  afterEach(() => {delete (window as {showSaveFilePicker?: unknown}).showSaveFilePicker})

  it('saves to the chosen file with every language name', async () => {
    const written: Blob[] = [], close = vi.fn()
    const picker = vi.fn().mockResolvedValue({name: 'my-ships.json', createWritable: async () => ({write: async (blob: Blob) => {written.push(blob)}, close})})
    ;(window as {showSaveFilePicker?: unknown}).showSaveFilePicker = picker
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    vi.mocked(api.request).mockResolvedValueOnce(named)
    page(report)
    fireEvent.click(screen.getByRole('button', {name: '导出舰船 JSON'}))
    await waitFor(() => expect(close).toHaveBeenCalledOnce())
    expect(picker.mock.calls[0]![0].suggestedName).toMatch(/^test-ships-.*\.json$/)
    const file = JSON.parse(await written[0]!.text())
    expect(file.ships[0].names.en).toBe('Belfast (Retrofit)')
    expect(file.ships[0].name).toBe('贝尔法斯特·改')
    expect(click).not.toHaveBeenCalled()
    expect(screen.getByText(/已保存到: my-ships\.json/)).toBeTruthy()
  })

  it('does nothing when the save window is cancelled', async () => {
    ;(window as {showSaveFilePicker?: unknown}).showSaveFilePicker = vi.fn().mockRejectedValue(Object.assign(new Error('cancel'), {name: 'AbortError'}))
    page(report)
    fireEvent.click(screen.getByRole('button', {name: '导出舰船 JSON'}))
    await waitFor(() => expect(onBusy.mock.calls).toEqual([[true], [false]]))
    expect(api.request).not.toHaveBeenCalled()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('downloads with names when the browser has no save window', async () => {
    const blobs: Blob[] = []
    const create = vi.spyOn(URL, 'createObjectURL').mockImplementation(blob => {blobs.push(blob as Blob); return 'blob:test'})
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    vi.mocked(api.request).mockResolvedValueOnce(named)
    page(report)
    fireEvent.click(screen.getByRole('button', {name: '导出舰船 JSON'}))
    await waitFor(() => expect(click).toHaveBeenCalledOnce())
    expect(create).toHaveBeenCalledOnce()
    expect(JSON.parse(await blobs[0]!.text()).ships[0].names.en).toBe('Belfast (Retrofit)')
  })
})

describe('EN server support', () => {
  const pending = {...report, pending_revision: 'p1', pending_changes: [{
    id: 'ship:1', operation: 'add', kind: 'ship', ship_id: null, group_type: 20212, name: '贝尔法斯特·改',
    names: {cn: '贝尔法斯特·改', en: 'Belfast (Retrofit)'}, before: null,
    after: {name: '贝尔法斯特·改', level: 125, names: {cn: '贝尔法斯特·改', en: 'Belfast (Retrofit)'}},
    fields: ['name', 'level'], candidates: [],
  }]} as DockReport

  it('shows pending ships in the interface language', () => {
    app.language = 'en-US'
    page(pending)
    expect(screen.getByRole('heading', {name: /Belfast \(Retrofit\)/})).toBeTruthy()
    expect(screen.getByText(/Belfast \(Retrofit\) \/ /)).toBeTruthy()
    expect(screen.queryByText(/贝尔法斯特/)).toBeNull()
  })

  it('keeps the catalog name when the language has no local name', () => {
    app.language = 'zh-CN'
    page(pending)
    expect(screen.getByRole('heading', {name: /贝尔法斯特·改/})).toBeTruthy()
  })

  it('allows scanning on CN, EN and JP instances only', () => {
    const blocked = translateUi('zh-CN', 'mind.scanUnsupported')
    const scan = () => screen.getByRole<HTMLButtonElement>('button', {name: translateUi('zh-CN', 'analysis.scan')})
    for (const [region, allowed] of [['cn', true], ['en', true], ['jp', true], ['tw', false]] as const) {
      app.instances = [{name: 'test', status: 'stopped', region}]
      const view = page(report)
      expect(scan().disabled).toBe(!allowed)
      expect(scan().title === blocked).toBe(!allowed)
      view.unmount()
    }
  })
})
