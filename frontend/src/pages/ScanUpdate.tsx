/**
 * @fileoverview 船坞扫描与待确认差异确认页：配置扫描或导入舰船快照，查看读取进度，逐条确认入库。
 */

import {Button} from '../components/ui/button'
import {useEffect, useRef, useState} from 'react'
import type {ChangeEvent} from 'react'
import {api} from '../api/client'
import type {DockReport, LedgerDifference} from '../api/types'
import {useApp, useConnection} from '../app/context'
import {ActionGroup, ErrorBox, Modal, Panel, PanelBody, PanelHeading} from '../components/ui'
import {LoadBoundary} from '../components/ui/load-boundary'
import {Select, SelectContent, SelectItem, SelectTrigger, SelectValue} from '../components/official-ui/select'
import {Input} from '../components/official-ui/input'
import {Checkbox} from '../components/official-ui/checkbox'
import type {MindShip} from '../mind/types'
import type {UiKey} from '../i18n'
import {useFleetPreference} from '../fleet-tech/preferences'
import {shipName, type ShipNames} from '../fleet-tech/shipNames'
import {skillLevelLabel, statLabels} from './FleetShipDetails'
import {FleetVirtualList} from './FleetVirtualViews'

const operationLabels = {
  add: 'analysis.operationAdd', update: 'analysis.operationUpdate',
  remove: 'analysis.operationRemove', resolve: 'analysis.operationResolve',
} as const satisfies Record<LedgerDifference['operation'], UiKey>
const fieldLabels = {
  name: 'analysis.name', level: 'analysis.level', extra_exp: 'analysis.extraExp',
  form: 'analysis.form', owned: 'analysis.owned', full_star: 'analysis.fullStar', lv120: 'analysis.lv120',
  affinity: 'analysis.affinity', oil: 'analysis.oil', power: 'analysis.power', skills: 'analysis.skillLevels',
  base_stats: 'analysis.baseStats',
} as const satisfies Record<string, UiKey>
function isDisplayField(key: string): key is keyof typeof fieldLabels {
  return Object.hasOwn(fieldLabels, key)
}

/**
 * 筛出可整批接受的安全变更（只含 add/update），对应「确认无歧义的新增和更新」按钮；
 * resolve 要逐条指定目标卡片、remove 要二次确认，都不进这一批。
 */
type SaveFileHandle = {name: string; createWritable: () => Promise<{write: (data: Blob) => Promise<void>; close: () => Promise<void>}>}
type SaveFilePicker = (options: {suggestedName: string; types: {description: string; accept: Record<string, string[]>}[]}) => Promise<SaveFileHandle>

/**
 * 打开浏览器的「另存为」窗口选择导出位置。
 * 返回文件句柄；用户取消返回 null；浏览器不支持（无 showSaveFilePicker）返回 undefined，由调用方改为下载。
 */
export async function chooseSaveFile(suggestedName: string): Promise<SaveFileHandle | null | undefined> {
  const picker = (window as unknown as {showSaveFilePicker?: SaveFilePicker}).showSaveFilePicker
  if (typeof picker !== 'function') return undefined
  try {
    return await picker.call(window, {suggestedName, types: [{description: 'JSON', accept: {'application/json': ['.json']}}]})
  } catch (error) {
    if ((error as {name?: string})?.name === 'AbortError') return null
    throw error
  }
}

export function safeScanChanges(changes: LedgerDifference[]) {return changes.filter(item => item.operation === 'add' || item.operation === 'update')}
/**
 * 船坞扫描更新页：三段式流程——开始读取（扫描/导入）、读取进度、逐条确认待确认差异。
 * 写操作都携带当前 report.revision 提交；组件卸载后的异步回调一律丢弃。
 *
 * @param report 最近一次确认的船坞报告，缺省时页面停在加载态。
 * @param locked 外层锁定开关，锁定时全部操作禁用。
 */
export function ScanUpdate({instance, report, locked, onReport, onBusy}: {instance: string; report?: DockReport; locked: boolean; onReport: (report: DockReport) => void; onBusy: (busy: boolean) => void}) {
  // alive 挡住卸载后的迟到回调：扫描、导入的耗时可能超过用户停留在页面的时间。
  const alive = useRef(true)
  const importInput = useRef<HTMLInputElement>(null), screenshotInput = useRef<HTMLInputElement>(null)
  useEffect(() => {alive.current = true; return () => {alive.current = false}}, [])
  const publish = (value: DockReport) => {if (alive.current) onReport(value)}
  const {ui, language, instances, notify} = useApp(), connection = useConnection()
  const [min, setMin] = useFleetPreference<string>(instance, 'scan.min', '1'), [max, setMax] = useFleetPreference<string>(instance, 'scan.max', '125'), [error, setError] = useState(''), [progress, setProgress] = useState('')
  const [options, setOptions] = useState<Pick<DockReport, 'scan_attributes' | 'scan_skills' | 'overwrite_scan'>>({})
  const [targets, setTargets] = useState<Record<string, string>>({}), [removal, setRemoval] = useState('')
  const [batchRevision, setBatchRevision] = useState<string | null>(null)
  // 新一轮待确认差异到达后，旧的目标卡片选择与移除确认全部作废。
  useEffect(() => {setTargets({}); setRemoval('')}, [report?.pending_revision])
  const current = instances.find(item => item.name === instance), scanning = current?.status === 'running' && ['DockScan', 'dock_scan'].includes(current.currentTask ?? '')
  const pending = report?.pending_changes ?? [], safe = safeScanChanges(pending)
  const counts = {add: 0, update: 0, remove: 0, resolve: 0}
  for (const item of pending) counts[item.operation]++
  const batchCount = pending.length - counts.resolve
  const reading = report?.pending_read
  const disabled = locked || connection !== 'ready' || !report
  const overwrite = options.overwrite_scan ?? report?.overwrite_scan ?? false
  const taskBlock = !current || current.status === 'running' || current.status === 'updating' ? ui('mind.scanRunning') : current.region && !['cn', 'en', 'jp'].includes(current.region) ? ui('mind.scanUnsupported') : ''
  const startReason = taskBlock || (pending.length && !overwrite ? ui('analysis.pendingBlock') : '')
  async function action(work: () => Promise<void>) {
    if (disabled) return
    onBusy(true); setError('')
    try {await work()} catch (e) {if (alive.current) setError((e as Error).message)} finally {if (alive.current) onBusy(false)}
  }
  async function run() {
    if (startReason) return
    await action(async () => {
      const low = overwrite ? 1 : Number(min), high = overwrite ? 125 : Number(max)
      if (!overwrite && (!min.trim() || !max.trim() || !Number.isInteger(low) || !Number.isInteger(high) || low < 1 || high > 125 || low > high)) throw new Error(ui('mind.invalidRange'))
      publish(await api.request('dock.configure', {instance, min_level: low, max_level: high, ...options}))
      if (!alive.current) return
      setOptions({})
      await api.request('tasks.run', {instance, task: 'DockScan'}); notify(ui('mind.scanStarted'))
    })
  }
  async function exportShips() {
    await action(async () => {
      const exportedAt = new Date().toISOString()
      const filename = `${instance}-ships-${exportedAt.replace(/[:.]/g, '-')}.json`
      // 支持「另存为」的浏览器先选保存位置（需在点击后立即调用）；取消则不导出。
      // 不支持时（如非安全来源）沿用浏览器下载。
      const target = await chooseSaveFile(filename)
      if (target === null) return
      // 导出前重新拉一次报告：不沿用页面上的旧快照，文件里始终是最新确认结果。
      const latest = await api.request('dock.report', {instance})
      if (!alive.current) return
      publish(latest)
      // 保留各服显示名（names）便于阅读；导回时忽略该字段，仍按国服目录名与群组识别。
      const blob = new Blob([JSON.stringify({version: 1, exported_at: exportedAt, ...latest}, null, 2) + '\n'], {type: 'application/json;charset=utf-8'})
      if (target) {
        const writable = await target.createWritable()
        await writable.write(blob)
        await writable.close()
        setProgress(`${ui('analysis.exportSaved')}: ${target.name}`)
        return
      }
      const url = URL.createObjectURL(blob), link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      // 回收 blob URL 延后到下一个事件循环：下载请求还没发完就被回收可能截断下载。
      try {link.click()} finally {link.remove(); setTimeout(() => URL.revokeObjectURL(url), 0)}
    })
  }
  async function upload(event: ChangeEvent<HTMLInputElement>, screenshot: boolean) {
    const files = Array.from(event.target.files ?? []); event.target.value = ''
    if (!files.length || pending.length) return
    await action(async () => {
      const ships: MindShip[] = []
      for (const file of files) {
        if (!alive.current) return
        if (file.size > 5_500_000) throw new Error(ui('mind.tooMany'))
        setProgress(file.name)
        // reader.result 是 dataURL：按第一个逗号切掉前缀，只把 base64 内容发给接口。
        const content = await new Promise<string>((resolve, reject) => {const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1] ?? ''); reader.onerror = () => reject(reader.error); reader.readAsDataURL(file)})
        const value = await api.request(screenshot ? 'mind.recognize' : 'mind.import', {instance, filename: file.name, content})
        ships.push(...value.ships)
      }
      if (!alive.current) return
      if (!report) return
      publish(await api.request('dock.stageImport', {instance, revision: report.revision, ships})); setProgress(ui('analysis.received'))
    })
  }
  async function review(accept: boolean, items: LedgerDifference[]) {
    await action(async () => {
      // 目标卡片选「新增独立卡片」时 ship_id 传 null：null 即不归属任何已有舰船。
      if (!report || report.pending_revision === null) return
      publish(await api.request('dock.review', {instance, revision: report.revision, pending_revision: report.pending_revision, decisions: items.map(item => ({id: item.id, accept, ...(accept && item.operation === 'resolve' ? {ship_id: targets[item.id] === 'new' ? null : Number(targets[item.id])} : {})}))}))
    })
  }
  async function applyPending() {
    setBatchRevision(null)
    if (!report?.pending_revision || report.pending_revision !== batchRevision) return
    await action(async () => {
      publish(await api.request('dock.applyPending', {instance, revision: report.revision, pending_revision: batchRevision}))
    })
  }
  function fieldValue(key: string, value: unknown): string {
    if (key === 'full_star') return ui(value === true ? 'analysis.fullStarYes' : value === false ? 'analysis.fullStarNo' : 'analysis.unknownValue')
    if (key === 'skills' && Array.isArray(value)) return value.map(skillLevelLabel).join(' · ')
    if (key === 'base_stats' && value && typeof value === 'object') return Object.entries(statLabels)
      .filter(([stat]) => Object.hasOwn(value, stat))
      .map(([stat, label]) => `${ui(label)} ${display((value as Record<string, unknown>)[stat])}`).join(' · ')
    return display(value)
  }
  function display(value: unknown): string {
    if (value === null || value === undefined || value === '') return ui('analysis.unknownValue')
    if (typeof value === 'object') return Object.entries(value).map(([key, item]) => `${key}: ${fieldValue(key, item)}`).join(' / ')
    return String(value)
  }
  function text(value: Record<string, unknown> | null): string {
    if (!value) return '—'
    return Object.entries(value).flatMap(([key, item]) => isDisplayField(key)
      && (!['affinity', 'oil', 'power', 'skills', 'base_stats'].includes(key) || item != null)
      ? [`${ui(fieldLabels[key])}: ${key === 'name' && typeof item === 'string' ? shipName({name: item, names: value.names as ShipNames | undefined}, language) : fieldValue(key, item)}`] : []).join(' / ')
  }
  return <div className="fleet-ledger">
    {error && <ErrorBox message={error}/>}{!report && <LoadBoundary ready={false}/>}
    <Panel><PanelHeading title={`1. ${ui('analysis.startRead')}`}/><PanelBody className="scan-panel-body">{!overwrite && <p>{ui('analysis.readFields')}</p>}<p>{ui(overwrite ? 'analysis.overwriteHint' : 'analysis.scanHint')}</p>
      <div className="mind-toolbar"><label>{ui('mind.minLevel')}<Input type="number" min={1} max={125} value={overwrite ? '1' : min} disabled={disabled || !!startReason || overwrite} onChange={e => setMin(e.target.value)}/></label><label>{ui('mind.maxLevel')}<Input type="number" min={1} max={125} value={overwrite ? '125' : max} disabled={disabled || !!startReason || overwrite} onChange={e => setMax(e.target.value)}/></label><Button disabled={disabled || !!startReason} title={startReason} onClick={() => void run()}>{ui('analysis.scan')}</Button>{scanning && <Button variant="outline" disabled={disabled} onClick={() => void action(async () => {await api.request('scheduler.stop', {instance})})}>{ui('mind.stop')}</Button>}</div>
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        {([['scan_attributes', 'analysis.scanAttributes'], ['scan_skills', 'analysis.scanSkills']] as const).map(([key, label]) =>
          <label className="flex items-center gap-2" key={key}><Checkbox checked={options[key] ?? report?.[key] ?? true} disabled={disabled || !!startReason}
            onCheckedChange={checked => setOptions(previous => ({...previous, [key]: checked === true}))}/>{ui(label)}</label>)}
        <label className="flex items-center gap-2"><Checkbox checked={overwrite} disabled={disabled || !!taskBlock}
          onCheckedChange={checked => setOptions(previous => ({...previous, overwrite_scan: checked === true}))}/>{ui('analysis.overwriteScan')}</label>
      </div>
      <div className="mind-toolbar"><Button type="button" variant="outline" disabled={disabled || !!pending.length} onClick={() => importInput.current?.click()}>{ui('mind.import')}</Button><input ref={importInput} type="file" accept=".json,.csv,.xlsx" multiple hidden disabled={disabled || !!pending.length} onChange={event => void upload(event, false)}/><Button type="button" variant="outline" disabled={disabled || !!pending.length} onClick={() => screenshotInput.current?.click()}>{ui('mind.screenshots')}</Button><input ref={screenshotInput} type="file" accept="image/*" multiple hidden disabled={disabled || !!pending.length} onChange={event => void upload(event, true)}/><Button variant="outline" disabled={disabled} title={ui('analysis.exportHint')} onClick={() => void exportShips()}>{ui('analysis.exportJson')}</Button></div>
      <p>{ui('analysis.exportHint')}</p>
      {!!pending.length && !overwrite && <p role="status">{ui('analysis.pendingBlock')}</p>}
      <details><summary>{ui('analysis.importLegacy')}</summary><p>{ui('analysis.legacyHint')}</p><Button variant="outline" disabled={disabled || !!pending.length || report?.legacy_imported} onClick={() => void action(async () => {if (!report) return; publish(await api.request('dock.importLegacy', {instance, revision: report.revision})); setProgress(ui('analysis.received'))})}>{ui(report?.legacy_imported ? 'analysis.legacyImported' : 'analysis.importLegacy')}</Button></details>
    </PanelBody></Panel>
    <Panel><PanelHeading title={`2. ${ui('analysis.progress')}`}/><PanelBody className="scan-panel-body"><p role="status">{scanning ? ui('mind.scanInProgress') : pending.length ? ui('analysis.received') : reading ? ui('analysis.readSaved') : progress || ui('analysis.empty')}</p><p>{ui('analysis.readCount')}: {reading?.observed_count ?? '—'} · {ui('analysis.review')}: {reading?.review_count ?? '—'} · {ui(reading?.complete ? 'analysis.complete' : 'analysis.partial')}</p>{reading && <p>{ui('analysis.time')}: {reading.updated_at} · {reading.source === 'overwrite' ? ui('analysis.overwriteScan') : reading.source}</p>}<p>{ui('analysis.confirmedCount')}: {report?.ships.length ?? 0} · {ui('analysis.pendingCount')}: {pending.length}</p></PanelBody></Panel>
    <Panel><PanelHeading title={`3. ${ui('analysis.pending')}`}/><PanelBody className="scan-panel-body">{!overwrite && <p>{ui('analysis.pendingHint')}</p>}
      <p>{(Object.keys(counts) as (keyof typeof counts)[]).map(operation => `${ui(operationLabels[operation])}: ${counts[operation]}`).join(' · ')}</p>
      <div className="mind-toolbar">
        {counts.remove > 0 && <Button disabled={disabled} onClick={() => setBatchRevision(report?.pending_revision ?? null)}>{ui('analysis.applyPending')} ({batchCount})</Button>}
        {(safe.length > 0 || counts.remove === 0) && <Button variant={counts.remove ? 'outline' : 'default'} disabled={disabled || !safe.length} onClick={() => void review(true, safe)}>{ui('analysis.safeAccept')} ({safe.length})</Button>}
        <Button variant="outline" disabled={disabled || !pending.length} onClick={() => void review(false, pending)}>{ui('analysis.rejectAll')}</Button>
      </div>
      {batchRevision !== null && batchRevision === report?.pending_revision && <Modal title={ui('analysis.applyPending')} onClose={() => setBatchRevision(null)}>
        <p>{ui('analysis.applyPendingHint')}</p>
        <p>{ui('analysis.operationAdd')} {counts.add} · {ui('analysis.operationUpdate')} {counts.update} · {ui('analysis.operationRemove')} {counts.remove}</p>
        <ActionGroup><Button variant="outline" onClick={() => setBatchRevision(null)}>{ui('common.cancel')}</Button>
          <Button variant="destructive" disabled={disabled} onClick={() => void applyPending()}>{ui('analysis.confirmApplyPending')}</Button></ActionGroup>
      </Modal>}
      {pending.length ? <FleetVirtualList items={pending} getKey={item => item.id} rowHeight={170} label={ui('analysis.pending')} renderItem={item =>
        <article className="ledger-difference" key={item.id}>
          <h3>{(item.name && shipName(item, language)) || ui(item.kind === 'technology' ? 'analysis.technologyKind' : item.kind === 'nation' ? 'analysis.nationKind' : 'analysis.shipKind')} · {ui(operationLabels[item.operation])}</h3>
          <p>{ui('analysis.before')}: {text(item.before)}</p>
          <p>{ui('analysis.after')}: {text(item.after)}</p>
          {item.operation === 'resolve' && <label>{ui('analysis.target')}<Select disabled={disabled} value={targets[item.id] || '__choose__'} onValueChange={value => setTargets({...targets, [item.id]: value === '__choose__' ? '' : value})}><SelectTrigger aria-label={`${ui('analysis.target')} ${item.id}`}><SelectValue/></SelectTrigger><SelectContent><SelectItem value="__choose__">{ui('analysis.chooseTarget')}</SelectItem><SelectItem value="new">{ui('analysis.addAsNew')}</SelectItem>{item.candidates.map(candidate => <SelectItem key={candidate.id} value={String(candidate.id)}>{shipName(candidate, language)} #{candidate.id} · Lv.{candidate.level}</SelectItem>)}</SelectContent></Select></label>}
          {item.operation === 'remove' && <p>{ui('analysis.retireHint')}</p>}
          <Button disabled={disabled || item.operation === 'resolve' && !targets[item.id]} aria-label={`${ui('analysis.accept')} ${item.id}`} onClick={() => {if (item.operation === 'remove' && removal !== item.id) setRemoval(item.id); else void review(true, [item])}}>{ui(item.operation === 'remove' && removal === item.id ? 'analysis.retireConfirm' : 'analysis.accept')}</Button>{' '}
          <Button variant="outline" disabled={disabled} onClick={() => void review(false, [item])}>{ui('analysis.reject')}</Button>
        </article>}/> : <p>{ui('analysis.noPending')}</p>}
    </PanelBody></Panel>
  </div>
}
