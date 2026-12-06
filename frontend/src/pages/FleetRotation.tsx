/**
 * @fileoverview 舰队轮换（联动换船）规则编辑页：直接写 FleetInfo.FleetRotation 配置，并轮询展示后台换船进度。
 */

import {LoadBoundary} from '../components/ui/load-boundary'


import {Button} from '../components/ui/button'
import {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {usePageRead} from '../app/usePageRead'
import {Panel, PanelHeading} from '../components/ui/page'
import {Link, useParams} from 'react-router-dom'
import {Check, Ship} from 'lucide-react'
import {api} from '../api/client'
import type {Config} from '../api/types'
import {useApp, useConnection} from '../app/context'
import {editor} from '../config/editors'
import {expectConfig, isConfigConflict} from '../config/expectConfig'
import {Checkbox} from '../components/official-ui/checkbox'
import {Label} from '../components/ui/label'
import {Modal, PageTitle} from '../components/ui'
import {FleetCandidatePicker, candidateName, type RotationCandidate} from './FleetCandidatePicker'
import {RemoteImage} from '../components/RemoteImage'
import {shipCardArtwork, unknownShipPortrait} from '../fleet-tech/ship-card-art'
import type {CatalogShip} from '../mind/types'

type Rule = {slots: number[]; sources: number[]; favourite?: boolean; candidates?: Record<string, RotationCandidate[]>}
type Rules = Record<string, Rule>
type Progress = Record<string, {last_source?: number; source?: number; favourite?: boolean; direct?: boolean; done?: number[]; pending?: unknown; rescan?: boolean}>
/** 舰队与舰位共用的编号范围 1–6。 */
const numbers = [1, 2, 3, 4, 5, 6] as const
const rotationProgress = (value: unknown): Progress => value && typeof value === 'object' && !Array.isArray(value) ? value as Progress : {}

/** 把任意存储值解析成六支舰队的联动规则表：缺失字段补空档，结构不合法（非对象或数组）时抛错。 */
export function rotationRules(value: unknown): Rules {
  const parsed = typeof value === 'string' ? JSON.parse(value) : value ?? {}
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Invalid fleet rules')
  const records = parsed as Record<string, unknown>
  return Object.fromEntries(numbers.map(number => {
    const rule = records[String(number)]
    const fields = rule && typeof rule === 'object' && !Array.isArray(rule) ? rule as Record<string, unknown> : {}
    const candidates: Record<string, RotationCandidate[]> = {}
    if (fields.candidates !== undefined) {
      if (!fields.candidates || typeof fields.candidates !== 'object' || Array.isArray(fields.candidates)) throw new Error('Invalid candidate queues')
      for (const [slot, queue] of Object.entries(fields.candidates)) {
        if (!/^[1-6]$/.test(slot) || !Array.isArray(queue) || queue.length > 100) throw new Error('Invalid candidate queue')
        const seen = new Set<string>()
        candidates[slot] = queue.filter((item): item is RotationCandidate => {
          const name = typeof item === 'string' ? item : item?.name
          if (typeof name !== 'string' || !name.trim() || name !== name.trim() || name.length > 64
            || typeof item !== 'string' && (Object.keys(item).some(key => !['id', 'name'].includes(key)) || item.id !== undefined && (!Number.isSafeInteger(item.id) || item.id <= 0))) throw new Error('Invalid candidate identity')
          if (seen.has(name)) return false
          seen.add(name); return true
        })
      }
    }
    return [String(number), {slots: Array.isArray(fields.slots) ? fields.slots : [], sources: Array.isArray(fields.sources) ? fields.sources : [], favourite: fields.favourite === true, ...(fields.candidates === undefined ? {} : {candidates})}]
  }))
}

type FleetShip = {name?: string; level?: number; emotion?: number | null; slot?: number; group_type?: number; occupied?: boolean}

/** 仅编辑联动规则，不注册调度任务，不启动游戏。 */
export function FleetRotation() {
  const {instance = ''} = useParams()
  const {ui, language, instances, notify} = useApp(), connection = useConnection()
  const [rules, setRules] = useState<Rules>()
  const [picker, setPicker] = useState<{fleet: number; slot: number}>()
  const [progress, setProgress] = useState<Progress>({})
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [dirty, setDirty] = useState(false)
  const [conflict, setConflict] = useState(false)
  const running = instances.find(item => item.name === instance)?.status === 'running'
  const disabled = busy || connection !== 'ready'
  const load = useCallback(async () => {
    const config = await api.request('config.get', {instance})
    // Validate rules in the loader so invalid data reaches the shared error state.
    rotationRules(config.values.FleetInfo?.FleetRotation?.Rules)
    return config
  }, [instance])
  const loadCatalog = useCallback(() => api.request('mind.catalog', {instance}), [instance])
  const catalog = usePageRead(instance, connection === 'ready', loadCatalog)
  const loadDock = useCallback(() => api.request('dock.report', {instance}), [instance])
  const dock = usePageRead(instance, connection === 'ready' && !!picker, loadDock)
  const pollAfter = useCallback(() => running ? 3000 : 0, [running])
  const read = usePageRead(instance, connection === 'ready', load, pollAfter)
  const shipsByName = useMemo(() => {
    const index = new Map<string, CatalogShip>()
    for (const ship of catalog.data?.ships ?? []) {
      for (const name of [ship.name, ship.raw_name, ...Object.values(ship.names ?? {})]) {
        if (name) index.set(name, ship)
      }
    }
    return index
  }, [catalog.data?.ships])
  const formation = useMemo(() => {
    const raw = read.data?.values.FleetInfo?.FleetInfo?.Result
    if (!raw) return {} as Record<string, Record<string, Array<FleetShip | string>>>
    try {return (typeof raw === 'string' ? JSON.parse(raw) : raw) as Record<string, Record<string, Array<FleetShip | string>>>}
    catch {return {} as Record<string, Record<string, Array<FleetShip | string>>>}
  }, [read.data])
  const assigned = useMemo(() => new Set(Object.values(formation).flatMap(teams => Object.values(teams).flatMap(entries => entries.map(ship => typeof ship === 'string' ? ship : ship.occupied === false ? '' : ship.name).filter((name): name is string => !!name)))), [formation])
  const tooLong = !!rules && JSON.stringify(rules).length > 20000
  const baseline = useRef<{key: string; value?: Config}>({key: instance})
  if (baseline.current.key !== instance) baseline.current = {key: instance}
  const editing = useRef(false)
  editing.current = dirty || busy
  useEffect(() => {setDirty(false); setConflict(false); setError(''); setPicker(undefined)}, [instance])
  useEffect(() => {
    if (!read.data) return
    const values = read.data.values.FleetInfo?.FleetRotation
    if (!editing.current || baseline.current.value === undefined) {
      const next = rotationRules(values?.Rules)
      baseline.current.value = read.data
      setRules(next); setDirty(false)
    }
    setProgress(rotationProgress(values?.State))
  }, [instance, read.data])

  function change(fleet: number, field: 'slots' | 'sources', number: number) {
    setRules(previous => {
      if (!previous) return undefined
      const next = {...previous}, rule = {...(next[String(fleet)] ?? {slots: [], sources: []})}
      rule[field] = rule[field].includes(number) ? rule[field].filter(value => value !== number) : [...rule[field], number].sort()
      next[String(fleet)] = rule
      return next
    })
    setDirty(true)
  }

  async function save(reset = false) {
    if (!rules || tooLong) return
    setBusy(true); setError('')
    try {
      await editor(`config:${instance}`).settled()
      const result = await api.request('config.patch', {instance, changes: [
        ...expectConfig(baseline.current.value, [
        {path: 'FleetInfo.FleetRotation.Rules', value: JSON.stringify(rules)},
        ]),
        ...(reset ? [{path: 'FleetInfo.FleetRotation.State', value: {}}] : []),
      ]})
      baseline.current.value = result
      setConflict(false)
      read.setData(result)
      setProgress(rotationProgress(result.values.FleetInfo?.FleetRotation?.State))
      setDirty(false); notify(ui('rotation.saved'))
    } catch (error) {if (isConfigConflict(error)) setConflict(true); else setError((error as Error).message)}
    finally {setBusy(false)}
  }

  return <>
    <PageTitle className="mt-2 mb-3" title={ui('rotation.title')} actions={<div className="flex flex-wrap items-center gap-3">
      <Button variant="outline" disabled={disabled || running || !rules} onClick={() => void save(true)}>{ui('rotation.reset')}</Button>
      <Button disabled={disabled || !dirty || tooLong} onClick={() => void save()}>{ui('rotation.save')}</Button>
    </div>}/>
    <Panel className="mb-5 p-4 grid gap-1.5 text-xs">
      <p className="muted m-0">{ui('rotation.help')}</p>
      <p className="muted m-0">{ui('rotation.duplicates')}</p>
      <p className="muted m-0">{ui('rotation.favouriteHelp')}</p>
      <p className="m-0 pt-1"><Link className="underline underline-offset-4" to={`/i/${instance}/fleet?tab=training`}>{ui('training.title')} →</Link></p>
    </Panel>
    {tooLong && <p role="alert">{ui('rotation.queueLimit')}</p>}
    {conflict && <p className="mb-3" role="alert">{ui('edit.conflict')} <Button type="button" variant="outline" onClick={() => {setDirty(false); setConflict(false); read.reload()}}>{ui('edit.reloadDiscard')}</Button></p>}
    <LoadBoundary ready={!!rules && read.ready} error={error || read.error} retry={read.reload}>
    {rules && <div className="fleet-grid fleet-rotation-grid">{numbers.map(fleet => {
      const rule = rules[String(fleet)] ?? {slots: [], sources: [], favourite: false}
      const statusText = (progress[String(fleet)]?.pending || progress[String(fleet)]?.rescan) && !running
        ? ui('rotation.uncertain')
        : progress[String(fleet)]?.source
          ? ui('rotation.inProgress', {number: progress[String(fleet)]?.source ?? 0})
          : progress[String(fleet)]?.direct
            ? ui('rotation.lastCandidates')
          : progress[String(fleet)]?.favourite
            ? ui('rotation.lastFavourite')
            : progress[String(fleet)]?.last_source
              ? ui('rotation.last', {number: progress[String(fleet)]?.last_source ?? 0})
              : ui('rotation.none')
      const columns = [
        {key: 'vanguard', label: ui('fleet.vanguard'), slots: [4, 5, 6] as const},
        {key: 'main', label: ui('fleet.main'), slots: [1, 2, 3] as const},
      ]
      return <Panel key={fleet} className="flex flex-col" aria-label={ui('fleet.title', {number: fleet})}>
        <PanelHeading title={ui('fleet.title', {number: fleet})}/>
        {columns.map(column => {
          const entries = formation[column.key]?.[fleet] ?? []
          return <div className="fleet-column" key={column.key}>
            <h3>{column.label}</h3>
            <div className="fleet-member-grid">
              {column.slots.map((slot, index) => {
                const checked = rule.slots.includes(slot)
                const matched = entries.find(item => typeof item !== 'string' && item.slot === slot) ?? entries[index]
                const shipName = typeof matched === 'string' ? matched : matched?.name
                const level = typeof matched === 'string' ? undefined : matched?.level
                const info = shipName ? shipsByName.get(shipName) : undefined
                const group = typeof matched === 'string' ? info?.group_type : matched?.group_type ?? info?.group_type
                const artwork = shipName ? shipCardArtwork(group, !!info?.base_name && info.name !== info.base_name, info?.rarity ?? '', info?.nationality, undefined, language) : undefined
                const slotLabel = ui('fleet.slot', {number: slot})
                return <div key={slot} className="fleet-slot-editor"><button
                  type="button"
                  disabled={disabled}
                  aria-pressed={checked}
                  aria-label={`${slotLabel}${shipName ? ` · ${shipName}` : ''} · ${ui(checked ? 'rotation.swap' : 'rotation.keep')}`}
                  className={`fleet-member-card fleet-rotation-card${checked ? ' is-swap' : ' is-keep'}${!artwork ? ' fleet-empty-slot' : ''}`}
                  onClick={() => change(fleet, 'slots', slot)}
                >
                  <div className="fleet-member-art" style={artwork ? {backgroundImage: `url("${artwork.background}")`} : undefined}>
                    {artwork
                      ? <RemoteImage src={artwork.portrait} fallbackSrc={unknownShipPortrait} alt="" loading="lazy" decoding="async" width={184} height={256} frameClassName="fleet-member-image"/>
                      : <Ship size={24} aria-hidden="true"/>}
                    <span className="fleet-member-position">{slotLabel}</span>
                    <span className={`fleet-rotation-badge${checked ? ' is-swap' : ''}`}>
                      {checked && <Check size={11} aria-hidden="true"/>}
                      {ui(checked ? 'rotation.swap' : 'rotation.keep')}
                    </span>
                    {level != null && <div className="fleet-member-art-footer"><span className="fleet-member-level"><small>Lv.</small>{level}</span></div>}
                  </div>
                  <div className="fleet-member-body">
                    <h4 title={shipName || slotLabel}>{shipName || slotLabel}</h4>
                  </div>
                </button>
                {checked && <div className="fleet-slot-candidates"><small>{ui('rotation.candidateCount', {count: rule.candidates?.[String(slot)]?.length ?? 0})}</small><Button type="button" variant="outline" size="sm" disabled={disabled} onClick={() => setPicker({fleet, slot})}>{ui('rotation.configureCandidates')}</Button><span title={(rule.candidates?.[String(slot)] ?? []).map(candidateName).join(' → ')}>{(rule.candidates?.[String(slot)] ?? []).slice(0, 3).map(candidateName).join(' → ')}</span></div>}
                </div>
              })}
            </div>
          </div>
        })}
        <details className="fleet-column fleet-rotation-fallback">
          <summary>{ui('rotation.fallbackSources')}</summary>
          <h3>{ui('rotation.sources')}</h3>
          <div className="fleet-rotation-sources">
            {numbers.filter(number => number !== fleet).map(number => {
              const checked = rule.sources.includes(number)
              return <Label key={number} htmlFor={`fleet-${fleet}-source-${number}`} className={`fleet-rotation-chip${checked ? ' is-active' : ''}`}>
                <Checkbox id={`fleet-${fleet}-source-${number}`} aria-label={ui('rotation.source', {number})} checked={checked} disabled={disabled} onCheckedChange={() => change(fleet, 'sources', number)}/>
                <span>{number}</span>
              </Label>
            })}
            <Label htmlFor={`fleet-${fleet}-favourite`} className={`fleet-rotation-chip${rule.favourite ? ' is-active' : ''}`}>
              <Checkbox id={`fleet-${fleet}-favourite`} checked={rule.favourite ?? false} disabled={disabled} onCheckedChange={next => {
                const favourite = next === true
                setRules(previous => previous ? {...previous, [String(fleet)]: {...(previous[String(fleet)] ?? {slots: [], sources: []}), favourite}} : undefined); setDirty(true)
              }}/>
              <span>{ui('rotation.favourite')}</span>
            </Label>
          </div>
        </details>
        <div className="fleet-column fleet-rotation-status"><p>{statusText}</p></div>
      </Panel>
    })}</div>}</LoadBoundary>
    {picker && (dock.ready && catalog.ready ? <FleetCandidatePicker key={`${instance}:${picker.fleet}:${picker.slot}`} instance={instance} slot={picker.slot} ships={dock.data!.ships} catalog={catalog.data!.ships} assigned={assigned} value={rules?.[String(picker.fleet)]?.candidates?.[String(picker.slot)] ?? []} disabled={disabled} onClose={() => setPicker(undefined)} onApply={queue => {
      setRules(previous => previous ? {...previous, [String(picker.fleet)]: {...previous[String(picker.fleet)]!, candidates: {...previous[String(picker.fleet)]?.candidates, [String(picker.slot)]: queue}}} : previous)
      setDirty(true)
    }}/> : <Modal title={ui('rotation.configureCandidates')} onClose={() => setPicker(undefined)}><LoadBoundary ready={false} error={dock.error || catalog.error} retry={() => {dock.reload(); catalog.reload()}}/></Modal>)}
  </>
}
