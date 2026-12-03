/**
 * @fileoverview 舰队科技页：技术点里程碑与阵营等级的就地登记、草稿暂存与加成汇总。
 */
import {Button} from '../components/ui/button'
import {Table, TableCell, TableHead, TableHeader, TableRow} from '../components/ui/table'
import {FleetFilterRow, fleetShipTypes as types, fleetAttributes as attrs, fleetRarities as rarities} from '../fleet-tech/filters'
import {useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState} from 'react'
import {Link, useParams, useSearchParams} from 'react-router-dom'
import {api} from '../api/client'
import {useApp, useConnection} from '../app/context'
import {usePageRead} from '../app/usePageRead'
import {ErrorBox, PageTitle} from '../components/ui'
import {LoadBoundary} from '../components/ui/load-boundary'
import {Select, SelectContent, SelectItem, SelectTrigger, SelectValue} from '../components/official-ui/select'
import {Input} from '../components/official-ui/input'
import {localeForLanguage} from '../i18n'
import {fleetFactionOrder, translateFleetTech} from '../fleet-tech/i18n'
import {useFleetPreference} from '../fleet-tech/preferences'
import {catalogRows, changeMilestone, complete, matches, milestones, recordFields, shipType, type Bonuses, type Change, type Milestone, type RecordField, type Row, type State} from '../fleet-tech/types'
import {technologyEfficiency} from '../mind/cultivation'
import {FleetTableBody} from './FleetVirtualViews'
import '../fleet-tech/style.css'

const stageLabel = {owned: 'get', full_star: 'star', lv120: 'Lv.120'}
const stateKey = (value: State) => value ? 'finished' : 'notFinished'
const stateSymbol = (value: State) => value ? '✓' : '—'
const nextState = (value: State): State => !value
const nameFor = (row: Row, language: string) => row.names[language === 'en-US' ? 'en' : language === 'ja-JP' ? 'jp' : language === 'zh-TW' ? 'tw' : 'cn'] || row.name
const pointsFor = (row: Row, key: Milestone) => row.technology?.[key === 'owned' ? 'pt_get' : key === 'full_star' ? 'pt_upgrage' : 'pt_level'] ?? 0
const maximumPoints = (row: Row) => milestones.reduce((sum, key) => sum + pointsFor(row, key), 0)
const nationOrder = (value: number) => {const index = fleetFactionOrder.indexOf(value); return index < 0 ? fleetFactionOrder.length : index}
const columns = ['code', 'name', 'nation', 'shipClass', 'get', 'star', 'Lv.120', 'total', 'unlock', 'completionBonus', 'efficiency', 'awakening_pending'] as const
type Column = typeof columns[number]
type Sort = {column: Column; direction: 'ascending' | 'descending'}
type Draft = {revision: string; changes: Record<number, Change>; nations: Record<string, number | null>}

/** 拼接解锁/满级加成文案：去重后的舰型 + 属性 + 数值，无技术时给破折号。 */
function effectFor(row: Row, stage: 'get' | 'level', tr: (key: string) => string) {
  const t = row.technology
  if (!t) return '—'
  return `${[...new Set(t[`add_${stage}_shiptype`].map(shipType))].map(type => tr(`type.${type}`)).join('/')} ${tr(`attr.${t[`add_${stage}_attr`]}`)}+${t[`add_${stage}_value`]}`
}

/**
 * 舰队科技明细表：里程碑与觉醒标记逐格切换，编辑结果经 onChange 报给父级草稿。
 * modified 里的行加草稿高亮，targetGroup 指定的行加定位高亮（深链滚动目标）。
 */
export function TechnologyTable({rows, language, tr, mindCosts = {}, editing = false, disabled = false, sort = {column: 'code', direction: 'ascending'}, onSort, onChange, modified = [], targetGroup, scrollLabel, detailed = true, resetKey = ''}: {
  rows: Row[]; language: string; tr: (key: string) => string; editing?: boolean; disabled?: boolean; sort?: Sort
  detailed?: boolean; scrollLabel?: string; resetKey?: string; mindCosts?: Record<string, number>
  onSort?: (column: Column) => void; onChange?: (row: Row, key: RecordField, value: State) => void; modified?: number[]; targetGroup?: string | null
}) {
  const tableWrapRef = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const wrapper = tableWrapRef.current
    const header = wrapper?.querySelector('thead')
    if (!wrapper || !header) return
    const updateHeaderHeight = () => wrapper.style.setProperty('--ft-header-height', `${header.getBoundingClientRect().height}px`)
    updateHeaderHeight()
    const observer = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(updateHeaderHeight)
    observer?.observe(header)
    window.addEventListener('resize', updateHeaderHeight)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', updateHeaderHeight)
      wrapper.style.removeProperty('--ft-header-height')
    }
  }, [])
  function header(column: Column, rowSpan = 1) {
    const label = tr(column === 'total' ? 'earnedPoints' : column)
    return <TableHead key={column} scope="col" rowSpan={rowSpan} className={`text-center ${column === 'name' ? 'ft-name-head' : ''} ${column === 'efficiency' || column === 'awakening_pending' ? 'ft-long-head' : ''}`} aria-sort={sort.column === column ? sort.direction : 'none'} title={column === 'efficiency' ? tr('efficiencyHint') : undefined}><Button type="button" variant="ghost" size="sm" onClick={() => onSort?.(column)}><span className={label.length <= 3 ? 'whitespace-nowrap' : undefined}>{label}</span><span aria-hidden="true">{sort.column === column ? sort.direction === 'ascending' ? '↑' : '↓' : '↕'}</span></Button></TableHead>
  }
  return <div ref={tableWrapRef} className="ft-table-wrap ft-technology-table"><Table scrollLabel={scrollLabel} aria-rowcount={rows.length + 2}><TableHeader className="sticky top-0 z-10"><TableRow>{(detailed ? columns.slice(0, 4) : columns.slice(1, 4)).map(column => header(column, 2))}<TableHead scope="colgroup" colSpan={4} className="text-center">{tr('points')}</TableHead><TableHead scope="colgroup" colSpan={detailed ? 2 : 1} className="text-center">{tr('statBonuses')}</TableHead>{detailed && <>{header('efficiency', 2)}{header('awakening_pending', 2)}</>}</TableRow><TableRow>{[...columns.slice(4, 8), ...(detailed ? ['unlock' as const] : []), 'completionBonus' as const].map(column => header(column))}</TableRow></TableHeader>
    <FleetTableBody items={rows} getKey={row => row.group_type} columns={detailed ? 12 : 8} headerRows={2}
      resetKey={resetKey} focusId={targetGroup} rowHeight={44} renderItem={row => {
    const title = `${tr('held')}: ${row.current_count} · ${row.current_level === null ? tr('unknown') : `Lv.${row.current_level}`}`
    const identityHighlight = row.lv120 ? 'ft-marked' : ''
    const efficiency = technologyEfficiency(row, mindCosts)
    return <TableRow key={row.group_type} id={`technology-${row.group_type}`} data-group={row.group_type} className={[complete(row) ? 'ft-complete' : '', modified.includes(row.group_type) ? 'ft-modified' : '', targetGroup === String(row.group_type) ? 'ft-target' : ''].filter(Boolean).join(' ')}>
      {detailed && <TableCell className={`text-center tabular-nums ${identityHighlight}`}>{String(row.code).padStart(3, '0')}</TableCell>}<TableCell className={`ft-name text-center ${identityHighlight} ft-rarity-${row.rarity}`}><Link to={`?tab=data&group=${row.group_type}`} title={`${nameFor(row, language)} · ${title}`}>{nameFor(row, language)}</Link></TableCell><TableCell className={`ft-description text-center ${identityHighlight}`}>{tr(`nation.${row.nationality}`)}</TableCell><TableCell className={`ft-description text-center ${identityHighlight}`}>{tr(`type.${shipType(row.type)}`)}</TableCell>
      {milestones.map(key => <TableCell key={key} className={`ft-point ft-state-${stateKey(row[key])} text-center`}><Button type="button" variant="ghost" size="sm" disabled={!editing || disabled} aria-pressed={row[key]} aria-label={`${row.name} · ${tr(stageLabel[key])} · ${tr(stateKey(row[key]))}`} title={editing ? tr('toggleMilestone') : tr(stateKey(row[key]))} onClick={() => onChange?.(row, key, nextState(row[key]))}><span className="ft-point-value"><b>{pointsFor(row, key)}</b><span className="ft-mark" aria-hidden="true">{stateSymbol(row[key])}</span></span></Button></TableCell>)}
      <TableCell className={`text-center tabular-nums ${complete(row) ? 'ft-marked' : ''}`} title={`${tr('confirmed')}: ${row.points}`}><strong>{row.points}</strong><span className="ft-point-cap"> / {maximumPoints(row)}</span></TableCell>
      {(detailed ? ['get', 'level'] as const : ['level'] as const).map(stage => {
        const key = stage === 'get' ? 'owned' : 'lv120', label = `${row.name} · ${tr(stage === 'get' ? 'unlock' : 'completionBonus')} · ${tr(stateKey(row[key]))}`
        return <TableCell key={stage} className={`ft-unlock text-center ${row[key] === true ? 'ft-marked' : ''}`}><Button type="button" variant="ghost" size="sm" disabled={!editing || disabled} aria-pressed={row[key]} aria-label={label} title={editing ? tr('toggleMilestone') : tr(stateKey(row[key]))} onClick={() => onChange?.(row, key, nextState(row[key]))}><span>{effectFor(row, stage, tr)}</span><span className="ft-mark" aria-hidden="true">{stateSymbol(row[key])}</span></Button></TableCell>
      })}
      {detailed && <>
      <TableCell className="text-center tabular-nums" title={efficiency.value == null ? undefined : `${efficiency.points} ÷ ${efficiency.mind?.toLocaleString(localeForLanguage(language))} × 1000（100→120）`}>{efficiency.value == null ? '—' : efficiency.value.toLocaleString(localeForLanguage(language), {minimumFractionDigits: 2, maximumFractionDigits: 2})}</TableCell>
      <TableCell className={`ft-flag text-center ${row.awakening_pending ? 'ft-awakening-pending' : ''}`}><Button type="button" variant="ghost" size="sm" disabled={!editing || disabled} aria-pressed={row.awakening_pending} aria-label={`${row.name} · ${tr('awakening_pending')} · ${tr(row.awakening_pending ? 'marked' : 'notMarked')}`} title={tr('awakeningHint')} onClick={() => onChange?.(row, 'awakening_pending', !row.awakening_pending)}><span className="ft-mark" aria-hidden="true">{stateSymbol(row.awakening_pending)}</span></Button></TableCell>
      </>}
    </TableRow>
    }}/></Table></div>
}

/**
 * 舰队科技页：明细表 + 筛选 + 加成汇总；编辑以草稿暂存 sessionStorage，保存时按 revision 提交。
 * 草稿的 revision 与当前报告不一致（stale）时禁止保存，防止覆盖扫描期间的新确认结果。
 */
export function FleetTechnology({reloadRef, busy, onBusy}: {reloadRef: {current: (() => void) | undefined}; busy: boolean; onBusy: (value: boolean) => void}) {
  const [search] = useSearchParams(), targetGroup = search.get('group')
  const {instance = ''} = useParams(), {language, ui, notify} = useApp(), connection = useConnection()
  const tr = (key: string) => key === 'Lv.120' ? key : translateFleetTech(language, key)
  const loadCatalog = useCallback(() => api.request('fleetTech.catalog', {instance}), [instance])
  const loadReport = useCallback(() => api.request('fleetTech.report', {instance}), [instance])
  const catalogRead = usePageRead(instance, connection === 'ready', loadCatalog), catalog = catalogRead.data
  const reportRead = usePageRead(instance, connection === 'ready', loadReport), report = reportRead.data
  const reading = catalogRead.busy || reportRead.busy
  const [error, setError] = useState('')
  const [query, setQuery] = useFleetPreference<string>(instance, 'technology.query', ''), [filters, setFilters] = useFleetPreference<Record<string, string[]>>(instance, 'technology.filters', {})
  const [sort, setSort] = useFleetPreference<Sort>(instance, 'technology.sort', {column: 'code', direction: 'ascending'})
  const [editing, setEditing] = useFleetPreference<boolean>(instance, 'technology.editing', false), [bonuses, setBonuses] = useFleetPreference<boolean>(instance, 'technology.bonuses', false), [extra, setExtra] = useFleetPreference<boolean>(instance, 'technology.extra', false)
  const [detailed, setDetailed] = useFleetPreference<boolean>(instance, 'technology.details', false)
  const [filtersOpen, setFiltersOpen] = useFleetPreference<boolean>(instance, 'technology.filtersOpen', false)
  // scope 是会话序号：切换实例或连接时自增，旧请求返回后凭 token 失配被丢弃；writing 防止保存重入。
  const scope = useRef(0), writing = useRef(false)
  const storageKey = `azurpilot.fleet-tech.v1.${instance}`
  const [draft, setDraft] = useState<Draft | null>(() => {
    try {
      const value = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null')
      if (!value || typeof value.revision !== 'string' || !value.changes || !value.nations) return null
      for (const change of Object.values(value.changes) as Record<string, unknown>[]) {
        for (const key of recordFields) if (key in change) change[key] = change[key] === true
        // 读回草稿时再套一次「未获得则满星与 Lv.120 一并撤销」的级联，与 changeMilestone 的规则保持一致。
        if (change.owned === false) {change.full_star = false; change.lv120 = false}
      }
      return value
    } catch {return null}
  })
  const dirty = !!draft && (!!Object.keys(draft.changes).length || !!Object.keys(draft.nations).length)
  const stale = dirty && !!report && draft.revision !== report.revision
  useEffect(() => {
    try {if (dirty) sessionStorage.setItem(storageKey, JSON.stringify(draft)); else sessionStorage.removeItem(storageKey)} catch { /* sessionStorage 不可用时草稿只丢持久化，页面功能不受影响。 */ }
  }, [draft, dirty, storageKey])
  useEffect(() => {
    const guard = (event: BeforeUnloadEvent) => {if (dirty) {event.preventDefault(); event.returnValue = ''}}
    window.addEventListener('beforeunload', guard)
    return () => window.removeEventListener('beforeunload', guard)
  }, [dirty])
  const rows = useMemo(() => catalog ? catalogRows(catalog, report?.ships ?? []).filter(row => row.technology) : [], [catalog, report])
  const previewRows = useMemo(() => rows.map(row => {
    const next = {...row, ...draft?.changes[row.group_type]}
    return {...next, points: milestones.reduce((sum, key) => sum + (next[key] === true ? pointsFor(next, key) : 0), 0)}
  }), [rows, draft])
  const levels = {...report?.nation_levels, ...draft?.nations}
  const totals = useMemo(() => {
    const shipBonuses: Bonuses = {}, nationBonuses: Bonuses = {}, bonuses: Bonuses = {}
    const add = (target: Bonuses, types: number[], attr: number, amount: number) => {
      for (const type of new Set(types.map(shipType))) {const values = target[String(type)] ??= {}; values[String(attr)] = (values[String(attr)] ?? 0) + amount}
    }
    for (const row of previewRows) {
      const t = row.technology
      if (!t) continue
      for (const stage of ['get', 'level'] as const) if (row[stage === 'get' ? 'owned' : 'lv120'] === true) {
        add(shipBonuses, t[`add_${stage}_shiptype`], t[`add_${stage}_attr`], t[`add_${stage}_value`])
        add(bonuses, t[`add_${stage}_shiptype`], t[`add_${stage}_attr`], t[`add_${stage}_value`])
      }
    }
    for (const [id, level] of Object.entries({...report?.nation_levels, ...draft?.nations})) {
      const entries = level ? catalog?.nations[id]?.[level - 1] : undefined
      if (entries) for (const [types, attr, amount] of entries) {add(nationBonuses, types, attr, amount); add(bonuses, types, attr, amount)}
    }
    return {shipBonuses, nationBonuses, bonuses, points: previewRows.reduce((sum, row) => sum + row.points, 0), counts: Object.fromEntries(milestones.map(key => [key, previewRows.filter(row => row[key] === true).length]))}
  }, [previewRows, report?.nation_levels, draft?.nations, catalog])
  const filtered = useMemo(() => {
    const collator = new Intl.Collator(localeForLanguage(language), {numeric: true}), previews = new Map(previewRows.map(row => [row.group_type, row]))
    const valueFor = (row: Row): string | number | null => {
      const t = row.technology
      if (!t) return null
      switch (sort.column) {
        case 'code': return row.code
        case 'name': return nameFor(row, language)
        case 'nation': return nationOrder(row.nationality)
        case 'shipClass': return types.indexOf(shipType(row.type))
        case 'get': return t.pt_get
        case 'star': return t.pt_upgrage
        case 'Lv.120': return t.pt_level
        case 'total': return row.points
        case 'unlock': return effectFor(row, 'get', tr)
        case 'completionBonus': return effectFor(row, 'level', tr)
        case 'awakening_pending': return Number(row.awakening_pending)
        case 'efficiency': return technologyEfficiency(row, catalog?.mind_costs_100_to_120 ?? {}).value
      }
    }
    // 筛选按原始行算：草稿改过的行保存前保持可见，即使它的草稿状态已不再命中筛选，免得编辑中整表跳动。
    return rows.filter(row => matches(row, filters, query)).sort((a, b) => {
      const left = valueFor(a), right = valueFor(b)
      if (left === null && right !== null) return 1
      if (right === null && left !== null) return -1
      const result = typeof left === 'number' && typeof right === 'number' ? left - right : collator.compare(String(left), String(right))
      return result * (sort.direction === 'ascending' ? 1 : -1) || a.code - b.code || a.group_type - b.group_type
    }).flatMap(row => {
      const preview = previews.get(row.group_type)
      return preview ? [preview] : []
    })
  }, [rows, previewRows, filters, query, sort, language, catalog?.mind_costs_100_to_120])
  const reload = useCallback(() => {
    if (connection !== 'ready' || writing.current || reading) return
    setError('')
    if (!catalog || catalogRead.error) catalogRead.reload()
    reportRead.reload()
  }, [connection, catalog, reading, catalogRead.error, catalogRead.reload, reportRead.reload])
  useLayoutEffect(() => {
    scope.current++; writing.current = false
    return () => {scope.current++; onBusy(false)}
  }, [connection, instance, onBusy])
  useLayoutEffect(() => {
    reloadRef.current = reload
    return () => {reloadRef.current = undefined}
  }, [reload, reloadRef])
  function change(row: Row, key: RecordField, value: State) {
    if (!report || busy || connection !== 'ready') return
    setDraft(current => {
      const changes = {...current?.changes}, original = rows.find(value => value.group_type === row.group_type)
      if (!original) return current
      const state = {group_type: row.group_type, owned: original.owned, full_star: original.full_star, lv120: original.lv120, awakening_pending: original.awakening_pending, ...current?.changes[row.group_type]}
      const next = key === 'awakening_pending' ? {...state, awakening_pending: value} : changeMilestone(state, key, value, row.full_star_rule)
      // 里程碑三项要整体记录，觉醒标记是独立开关：只动标记时不得牵连里程碑状态。
      const pending: Change = {group_type: row.group_type}
      if (milestones.some(field => next[field] !== original[field])) {
        for (const field of milestones) pending[field] = next[field]
      }
      if (next.awakening_pending !== original.awakening_pending) pending.awakening_pending = next.awakening_pending
      if (Object.keys(pending).length === 1) delete changes[row.group_type]; else changes[row.group_type] = pending
      const nations = current?.nations ?? {}
      return Object.keys(changes).length || Object.keys(nations).length ? {revision: current?.revision ?? report.revision, changes, nations} : null
    })
  }
  function changeNation(id: string, value: number | null) {
    if (!report) return
    setDraft(current => {
      const nations = {...current?.nations}, changes = current?.changes ?? {}
      if (value === (report.nation_levels[id] ?? null)) delete nations[id]; else nations[id] = value
      return Object.keys(changes).length || Object.keys(nations).length ? {revision: current?.revision ?? report.revision, changes, nations} : null
    })
  }
  async function save() {
    if (!report || !draft || !dirty || stale || writing.current) return
    const token = scope.current
    reportRead.invalidate()
    writing.current = true; onBusy(true); setError('')
    try {
      const changes = Object.values(draft.changes).map(change => {
        const original = rows.find(row => row.group_type === change.group_type)
        if (!original) return null
        // 觉醒标记单独改动时不得顺带重交或归一化里程碑状态：各项只在真变了时才进提交体。
        const final = {...original, ...change}
        return {group_type: change.group_type,
          ...(milestones.some(key => final[key] !== original[key]) ? {owned: final.owned, full_star: final.full_star, lv120: final.lv120} : {}),
          ...(final.awakening_pending !== original.awakening_pending ? {awakening_pending: final.awakening_pending} : {}),
        }
      }).filter((change): change is Change => change !== null)
      const value = await api.request('fleetTech.patch', {instance, revision: draft.revision, changes, nations: draft.nations})
      if (token === scope.current) {reportRead.setData(value); setDraft(null); notify(tr('saved'))}
    } catch (e) {if (token === scope.current) setError((e as Error).message)}
    finally {if (token === scope.current) {writing.current = false; onBusy(false)}}
  }
  async function mergeShips() {
    if (!report || dirty || writing.current) return
    const token = scope.current
    reportRead.invalidate()
    writing.current = true; onBusy(true); setError('')
    try {
      const value = await api.request('fleetTech.mergeShips', {instance, revision: report.revision})
      if (token === scope.current) {reportRead.setData(value); notify(tr('mergeSaved'))}
    } catch (e) {if (token === scope.current) setError((e as Error).message)}
    finally {if (token === scope.current) {writing.current = false; onBusy(false)}}
  }
  function group(key: string, options: [string, string][], label = tr(key === 'type' ? 'category' : key)) {
    return <FleetFilterRow filter={key} label={label} options={options} filters={filters} setFilters={setFilters} all={tr('all')}/>
  }
  function bonusList(values: Bonuses) {
    return <div className="ft-bonus-grid">{types.map(type => {
      const bonuses = values[String(type)]
      if (!bonuses || !Object.keys(bonuses).length) return null
      return <div key={type}><b>{tr(`type.${type}`)}</b> {attrs.flatMap(attr => {
        const value = bonuses[String(attr)]
        return value == null ? [] : [`${tr(`attr.${attr}`)}+${value}`]
      }).join(' · ')}</div>
    })}</div>
  }
  // Show a retry only after both reads settle, when the unified reload can run.
  const readError = reading ? '' : catalogRead.error || reportRead.error
  if (!catalog || !report) return <LoadBoundary ready={false} error={error || readError} retry={reload}/>
  const disabled = busy || connection !== 'ready'
  return <div className="fleet-technology">
    <PageTitle title={tr('title')}/>
    {(error || readError) && <ErrorBox message={error || readError} retry={reload}/>}
    <section className="ft-overview" aria-label={tr('progressTitle')}>
      <div className="ft-earned"><span>{tr('confirmed')}{dirty && <span className="ft-draft-label">{tr('draftPreview')}</span>}</span><strong>{totals.points.toLocaleString(localeForLanguage(language))}</strong><small>{tr('max')}: {catalog.max_points.toLocaleString(localeForLanguage(language))} · {tr('remainingPoints')}: {Math.max(0, catalog.max_points - totals.points).toLocaleString(localeForLanguage(language))}</small></div>
      <div className="ft-progress-metrics">{milestones.map(key => <div key={key}><span>{tr(stageLabel[key])}</span><strong>{totals.counts[key]}<small> / {rows.length}</small></strong></div>)}</div>
    </section>
    <details className="ft-guide"><summary>{tr('guide')}</summary><div className="ft-guide-content"><div><strong>{tr('points')}</strong><p>{tr('pointsHelp')}</p></div><div><strong>{tr('statBonuses')}</strong><p>{tr('bonusHelp')}</p></div><div><strong>{tr('efficiency')}</strong><p>{tr('efficiencyHelp')}</p></div><p>{tr('independentHint')}</p><p>{tr('four')}: {['1', '2', '3', '4'].map(id => `${tr(`nation.${id}`)} ${catalog.nation_points[id] ?? 0}`).join(' · ')}</p></div></details>
    <div className="ft-toolbar ft-secondary-tools"><Button variant="outline" disabled={disabled || dirty} title={dirty ? tr('saveBeforeMerge') : tr('mergeHint')} onClick={() => void mergeShips()}>{tr('mergeShips')}</Button><Button variant={bonuses ? 'secondary' : 'ghost'} aria-expanded={bonuses} aria-controls="fleet-tech-bonuses" onClick={() => setBonuses(!bonuses)}>{tr('bonuses')}</Button><Button variant={editing ? 'secondary' : 'ghost'} aria-pressed={editing} onClick={() => setEditing(!editing)}>{tr('edit')}</Button><Button variant={detailed || editing ? 'secondary' : 'ghost'} disabled={editing} aria-pressed={detailed || editing} onClick={() => setDetailed(!detailed)}>{tr('showDetails')}</Button></div>
    <div className="ft-quick-views" role="group" aria-label={tr('nextSteps')}><strong>{tr('nextSteps')}</strong>{['unfinished', 'ownedMissingStar', 'unowned', 'all'].map(key => {
      const selected = key === 'all' ? !filters.status?.length : filters.status?.length === 1 && filters.status[0] === key
      const count = rows.filter(row => matches(row, {...filters, status: key === 'all' ? [] : [key]}, query)).length
      return <Button key={key} variant={selected ? 'secondary' : 'ghost'} size="sm" aria-pressed={selected} onClick={() => setFilters(current => ({...current, status: key === 'all' ? [] : [key]}))}>{tr(key === 'unfinished' ? 'todo120' : key)}<span className="ft-view-count">{count}</span></Button>
    })}</div>

    <div className="ft-search"><Input aria-label={tr('search')} placeholder={tr('search')} value={query} onChange={event => setQuery(event.target.value)}/><span>{ui('mind.rowCount', {count: filtered.length})}</span><Button variant={filtersOpen ? 'secondary' : 'outline'} aria-expanded={filtersOpen} aria-controls="fleet-tech-filters" onClick={() => setFiltersOpen(!filtersOpen)}>{tr('filterControls')}{Object.values(filters).flat().length > 0 && ` (${Object.values(filters).flat().length})`}</Button></div>
    {filtersOpen && <section id="fleet-tech-filters" className="ft-filters">
      {group('type', [['front', tr('front')], ['back', tr('back')], ...types.map(value => [String(value), tr(`type.${value}`)] as [string, string])])}
      {group('rarity', rarities.map(value => [value, tr(`rarity.${value}`)]))}
      {group('nation', [...new Set(rows.map(row => row.nationality))].sort((a, b) => nationOrder(a) - nationOrder(b) || a - b).map(value => [String(value), tr(`nation.${value}`)]))}
      {group('bonusType', types.map(value => [String(value), tr(`type.${value}`)]))}
      {group('attr', attrs.map(value => [String(value), tr(`attr.${value}`)]))}
      {extra && <>{group('getBonusType', types.map(value => [String(value), tr(`type.${value}`)]), `${tr('unlock')} · ${tr('shipClass')}`)}{group('getAttr', attrs.map(value => [String(value), tr(`attr.${value}`)]), `${tr('unlock')} · ${tr('attr')}`)}{group('levelBonusType', types.map(value => [String(value), tr(`type.${value}`)]), `${tr('completionBonus')} · ${tr('shipClass')}`)}{group('levelAttr', attrs.map(value => [String(value), tr(`attr.${value}`)]), `${tr('completionBonus')} · ${tr('attr')}`)}</>}
      {group('status', ['incomplete', 'unfinished', 'notTrained120', 'missingStar', 'ownedMissingStar', 'awakening_pending', 'unowned', 'owned', 'lv120'].map(key => [key, tr(key === 'lv120' ? 'Lv.120' : key)]))}
      <div className="ft-filter-row"><strong>{tr('extra')}</strong><div className="ft-chips"><Button size="sm" variant={extra ? 'default' : 'outline'} aria-expanded={extra} onClick={() => {setExtra(!extra); if (extra) setFilters(current => {const next = {...current}; for (const key of ['getBonusType', 'getAttr', 'levelBonusType', 'levelAttr']) delete next[key]; return next})}}>{tr('extra')}</Button></div></div>
    </section>}
    {(editing || dirty || bonuses) && <div className="ft-toolbar ft-savebar"><Button disabled={disabled || !dirty || stale} onClick={() => void save()}>{ui('analysis.save')}</Button>{dirty && <><span role="status">{tr('pendingEdits')}: {Object.keys(draft.changes).length + Object.keys(draft.nations).length}</span><Button variant="outline" disabled={busy} onClick={() => {setDraft(null); setError('')}}>{ui('analysis.discard')}</Button></>}</div>}
    {stale && <p role="alert">{ui('analysis.stale')}</p>}
    {bonuses && <section id="fleet-tech-bonuses" className="ft-bonuses"><h2>{tr('bonuses')}{dirty && ` · ${tr('draftPreview')}`}</h2><div className="ft-nation-levels">{Object.entries(catalog.nations).map(([id, values]) => <label key={id}>{tr(`nation.${id}`)} {tr('factionLevel')}<Select disabled={disabled} value={levels[id] == null ? '__unspecified__' : String(levels[id])} onValueChange={value => changeNation(id, value === '__unspecified__' ? null : Number(value))}><SelectTrigger aria-label={`${tr(`nation.${id}`)} ${tr('factionLevel')}`}><SelectValue/></SelectTrigger><SelectContent><SelectItem value="__unspecified__">{tr('unspecified')}</SelectItem>{Array.from({length: values.length + 1}, (_, value) => <SelectItem key={value} value={String(value)}>{value}</SelectItem>)}</SelectContent></Select></label>)}</div><h3>{tr('shipBonuses')}</h3>{bonusList(totals.shipBonuses)}<h3>{tr('nationBonuses')}</h3>{bonusList(totals.nationBonuses)}<h3>{tr('total')}</h3>{bonusList(totals.bonuses)}<p>{tr('unknownImpact')}</p></section>}
    <div className="ft-table-heading"><h2>{tr('detailsTitle')}</h2><p>{tr('pointsLegend')}</p></div>
    {editing && <p className="ft-edit-hint">{tr('inlineEditHint')}</p>}
    <TechnologyTable resetKey={JSON.stringify([instance, query, filters, sort, language])} detailed={detailed || editing} scrollLabel={ui('analysis.technology')} rows={filtered} language={language} tr={tr} mindCosts={catalog.mind_costs_100_to_120} editing={editing} disabled={disabled} sort={sort} onSort={column => setSort(current => ({column, direction: current.column === column ? current.direction === 'ascending' ? 'descending' : 'ascending' : column === 'efficiency' ? 'descending' : 'ascending'}))} onChange={change} modified={Object.keys(draft?.changes ?? {}).map(Number)} targetGroup={targetGroup}/>
    {!filtered.length && <p>{ui('mind.empty')}</p>}
    <footer><small>{tr('version')}：{catalog.updated_at}</small><a href="https://wiki.biligame.com/blhx/舰队科技#舰队科技列表" target="_blank" rel="noreferrer">{tr('attribution')}</a></footer>
  </div>
}
