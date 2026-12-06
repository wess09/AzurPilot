/**
 * @fileoverview 舰队信息页：查看 FleetScan 扫描出的六支水面舰队和两支潜艇舰队编成，并提供扫描开关。
 */

import {LoadBoundary} from '../components/ui/load-boundary'
import {Button} from '../components/ui/button'


import {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {usePageRead} from '../app/usePageRead'
import {Panel, PanelHeading} from '../components/ui/page'
import {useParams} from 'react-router-dom'
import {Ship} from 'lucide-react'
import {api} from '../api/client'
import type {Config} from '../api/types'
import {useApp, useConnection} from '../app/context'
import {Checkbox} from '../components/official-ui/checkbox'
import {Label} from '../components/ui/label'
import {editor} from '../config/editors'
import {expectConfig, isConfigConflict} from '../config/expectConfig'
import {ErrorBox, PageTitle} from '../components/ui'
import {LogPanel} from '../components/LogPanel'
import {RemoteImage} from '../components/RemoteImage'
import {emotionArtwork, shipCardArtwork, unknownShipPortrait} from '../fleet-tech/ship-card-art'
import type {CatalogShip} from '../mind/types'

/**
 * 舰队信息页：展示扫描结果并控制 FleetScan 任务。
 *
 * 扫描进行中每 3 秒轮询一次最新结果；启动扫描前先把「扫描时更新心情」写进实例配置，
 * 任务按它决定是否更新心情。连接断开、后台更新或已有任务运行时只提示原因，不给操作入口。
 */
export function FleetInfoPage() {
  const {instance = ''} = useParams()
  const {ui, t, instances, notify} = useApp(), connection = useConnection()
  const current = instances.find(item => item.name === instance)
  const scanning = current?.status === 'running' && current.currentTask === 'FleetScan'
  const [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [dirty, setDirty] = useState(false), [conflict, setConflict] = useState(false)
  const [updateEmotion, setUpdateEmotion] = useState(true)
  const reason = connection !== 'ready' ? ui('mind.scanDisconnected')
    : !current ? ui('mind.scanLoading')
    : current.status === 'updating' ? ui('mind.scanUpdating')
    : current.status === 'running' && !scanning ? ui('mind.scanRunning') : ''

  const load = useCallback(() => api.request('config.get', {instance}), [instance])
  const loadCatalog = useCallback(() => api.request('mind.catalog', {instance}), [instance])
  const catalog = usePageRead(instance, connection === 'ready', loadCatalog)
  const pollAfter = useCallback(() => scanning ? 3000 : 0, [scanning])
  const read = usePageRead(instance, connection === 'ready', load, pollAfter)
  const baseline = useRef<{key: string; value?: Config}>({key: instance})
  if (baseline.current.key !== instance) baseline.current = {key: instance}
  const editing = useRef(false)
  editing.current = dirty || busy
  useEffect(() => {setDirty(false); setConflict(false); setError('')}, [instance])
  const loaded = read.ready
  const value = read.data?.values.FleetInfo?.FleetInfo?.Result
  useEffect(() => {
    if (read.data && (!editing.current || baseline.current.value === undefined)) {
      const next = read.data.values.FleetInfo?.FleetInfo?.UpdateEmotion !== false
      baseline.current.value = read.data
      setUpdateEmotion(next)
    }
  }, [instance, read.data])

  async function toggleScan() {
    setBusy(true); setError('')
    try {
      if (scanning) await api.request('scheduler.stop', {instance})
      else {
        await editor(`config:${instance}`).settled()
        const result = await api.request('config.patch', {instance, changes: expectConfig(baseline.current.value, [
          {path: 'FleetInfo.FleetInfo.UpdateEmotion', value: updateEmotion},
        ])})
        baseline.current.value = result
        setDirty(false); setConflict(false)
        read.setData(result)
        await api.request('tasks.run', {instance, task: 'FleetScan'})
        notify(ui('task.started'))
      }
    } catch (error) {if (isConfigConflict(error)) setConflict(true); else setError((error as Error).message)}
    finally {setBusy(false)}
  }

  return <>
    <PageTitle className="mt-2 mb-3" title={t('Task.FleetInfo.name')} actions={<div className="flex flex-wrap items-center gap-4">
      <span className="flex items-center gap-2.5"><Checkbox id="fleet-update-emotion" checked={updateEmotion} disabled={!loaded || scanning || busy || !!reason} onCheckedChange={next => {setUpdateEmotion(next === true); setDirty(true)}}/><Label htmlFor="fleet-update-emotion">{ui('fleet.updateEmotion')}</Label></span>
      <Button type="button" variant={scanning ? 'outline' : 'default'} disabled={!loaded || busy || !!reason} title={reason || undefined} onClick={() => void toggleScan()}>{scanning ? ui('mind.stop') : t('Task.FleetScan.name')}</Button>
    </div>}/>
    <p className="muted mb-4">{ui('rotation.duplicates')}</p>
    {reason && <p className="muted mb-3" role="status">{reason}</p>}
    {conflict && <p className="mb-3" role="alert">{ui('edit.conflict')} <Button type="button" variant="outline" onClick={() => {setDirty(false); setConflict(false); read.reload()}}>{ui('edit.reloadDiscard')}</Button></p>}
    <LoadBoundary ready={loaded} error={error || read.error} retry={read.reload}>{loaded && <FleetInfo value={value} catalog={catalog.data?.ships}/>}</LoadBoundary>
    {scanning && <Panel><h2>{ui('monitor.logs')}</h2><LogPanel/></Panel>}
  </>
}

/**
 * 渲染扫描结果：六支水面舰队显示先锋和主力，两支潜艇舰队单独展示。
 *
 * value 是后端原始结果，可能是对象或 JSON 字符串；解析失败整体显示错误框。
 * 舰位与心情超出合法范围时按「未知」显示，不猜测异常值。
 */
type FleetShip = {name: string; level?: number; emotion?: number | null; slot?: number; group_type?: number}

export function FleetInfo({value, catalog = []}: {value: unknown; catalog?: CatalogShip[]}) {
  const {ui, language} = useApp()
  const shipsByName = useMemo(() => {
    const index = new Map<string, CatalogShip>()
    for (const ship of catalog) {
      for (const name of [ship.name, ship.raw_name, ...Object.values(ship.names ?? {})]) {
        if (name) index.set(name, ship)
      }
    }
    return index
  }, [catalog])
  let fleets: Record<string, Record<string, Array<FleetShip | string>>>
  try {fleets = (typeof value === 'string' && value ? JSON.parse(value) : value) || {}} catch {return <ErrorBox message={ui('fleet.invalid')}/>}
  const groups = [
    {id: 'surface', label: ui('fleet.surface'), fleets: [1, 2, 3, 4, 5, 6], columns: {vanguard: ui('fleet.vanguard'), main: ui('fleet.main')}},
    {id: 'submarine', label: ui('fleet.submarine'), fleets: [1, 2], columns: {submarine: ui('fleet.submarine')}},
  ]
  return <div className="fleet-info-groups">{groups.map(group => <section className="fleet-info-group" key={group.id} aria-label={group.label}><h2>{group.label}</h2><div className="fleet-grid">{group.fleets.map(fleet => <Panel key={fleet}><PanelHeading title={ui('fleet.title', {number: fleet})} actions={<Ship size={18}/>}/>{Object.entries(group.columns).map(([key, label]) => <div className="fleet-column" key={key}><h3>{label}</h3><div className="fleet-member-grid">{fleets[key]?.[fleet]?.length ? fleets[key][fleet].map((ship, index) => {
    const name = typeof ship === 'string' ? ship : ship.name || ui('fleet.unknown')
    const info = shipsByName.get(name)
    const slot = typeof ship === 'string' ? undefined : ship.slot
    const position = slot != null && Number.isInteger(slot) && slot >= 1 && slot <= 6 ? ui('fleet.slot', {number: slot}) : ''
    const emotion = typeof ship === 'string' ? undefined : ship.emotion
    const emotionIcon = emotionArtwork(emotion)
    const morale = emotionIcon ? emotionIcon.value : ui('fleet.unknown')
    const level = typeof ship === 'string' ? undefined : ship.level
    const group = typeof ship === 'string' ? info?.group_type : ship.group_type ?? info?.group_type
    const artwork = shipCardArtwork(group, !!info?.base_name && info.name !== info.base_name, info?.rarity ?? '', info?.nationality, undefined, language)
    return <article className="fleet-member-card" key={index} aria-label={position ? `${position} · ${name}` : name} data-rarity={info?.rarity}>
      <div className="fleet-member-art" style={{backgroundImage: `url("${artwork.background}")`}}>
        <RemoteImage src={artwork.portrait} fallbackSrc={unknownShipPortrait} alt={name} loading="lazy" decoding="async" width={184} height={256} frameClassName="fleet-member-image"/>
        {position && <span className="fleet-member-position">{position}</span>}
        <span className="fleet-member-emotion" aria-label={ui('fleet.emotion', {value: morale})} title={ui('fleet.emotion', {value: morale})}>
          {emotionIcon && <img className="fleet-member-emotion-icon" src={emotionIcon.src} alt="" aria-hidden="true" width={22} height={22}/>}
          <span className="fleet-member-emotion-value">{morale}</span>
        </span>
        {level != null && <div className="fleet-member-art-footer"><span className="fleet-member-level"><small>Lv.</small>{level}</span></div>}
      </div>
      <div className="fleet-member-body"><h4 title={name}>{name}</h4></div>
    </article>
  }) : [1, 2, 3].map(position => <article className="fleet-member-card fleet-empty-slot" key={position} aria-label={ui('fleet.slot', {number: key === 'vanguard' ? position + 3 : position})}><div className="fleet-member-art"><Ship size={28} aria-hidden="true"/></div><div className="fleet-member-body"><h4>{ui('fleet.slot', {number: key === 'vanguard' ? position + 3 : position})}</h4><small>—</small></div></article>)}</div></div>)}</Panel>)}</div></section>)}</div>
}
