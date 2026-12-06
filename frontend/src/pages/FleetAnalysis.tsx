/**
 * @fileoverview 舰队统一页：整合编队、换船、装备、科技、养成与舰船台账，并提供独立舰船扫描任务页。
 */

import {Button} from '../components/ui/button'
import {Tabs, TabsContent, TabsList, TabsTrigger} from '../components/ui/tabs'
import {useCallback, useEffect, useRef, useState} from 'react'
import {Navigate, useParams, useSearchParams} from 'react-router-dom'
import {api} from '../api/client'
import type {DockReport} from '../api/types'
import {usePageRead} from '../app/usePageRead'
import {LoadBoundary} from '../components/ui/load-boundary'
import {useApp, useConnection} from '../app/context'
import {PageTitle} from '../components/ui'
import {useFleetPreference} from '../fleet-tech/preferences'
import {MindCalculator} from './MindCalculator'
import {FleetTechnology} from './FleetTechnology'
import {FleetLedger} from './FleetLedger'
import {ScanUpdate} from './ScanUpdate'
import {FleetInfoPage} from './FleetInfoPage'
import {FleetRotation} from './FleetRotation'
import {FleetTraining} from './FleetTraining'
import {FleetEquipment} from './FleetEquipment'
import '../mind/mind.css'
import './fleet-analysis.css'

/**
 * 舰队统一页：页内分类复用各功能的配置与数据流；旧舰船数据入口仍提供三个数据分类。
 *
 * 子页经 onBusy/onReport 上报写状态与新报告；写入开始时使正在进行的读取失效，
 * 避免旧装载覆盖子页刚提交的数据。写入期间标签页切换与刷新按钮一并禁用。
 */
export function FleetAnalysis({scanOnly = false, unified = false}: {scanOnly?: boolean; unified?: boolean} = {}) {
  const {instance = ''} = useParams(), [params, setParams] = useSearchParams()
  const {ui, t, instances} = useApp(), connection = useConnection()
  const [dockBusy, setDockBusy] = useState(false)
  const loadReport = useCallback(() => api.request('dock.report', {instance}), [instance])
  const read = usePageRead(instance, connection === 'ready', loadReport), report = read.data
  const runtime = instances.find(item => item.name === instance)
  const scanning = runtime?.status === 'running' && ['DockScan', 'dock_scan'].includes(runtime.currentTask ?? '')
  const runningScan = useRef<string>(undefined)
  const reload = read.reload
  useEffect(() => {
    if (runningScan.current === instance && !scanning) reload({silent: true})
    runningScan.current = scanning ? instance : undefined
  }, [instance, scanning, reload])
  const [technologyBusy, setTechnologyBusy] = useState(false), busy = dockBusy || technologyBusy
  const technologyReload = useRef<(() => void) | undefined>(undefined)
  const [lastTab, setLastTab] = useFleetPreference<string>(instance, unified ? 'page' : 'tab', unified ? 'info' : 'data')
  const value = params.get('tab') ?? (lastTab === 'scan' ? 'data' : lastTab), tab = value === 'technology' || value === 'mind' || (unified && ['info', 'rotation', 'training', 'equipment'].includes(value)) ? value : 'data'
  useEffect(() => {if (!scanOnly && value !== 'scan') setLastTab(tab)}, [instance, tab, scanOnly, value])
  useEffect(() => {setDockBusy(false)}, [instance, tab])
  const onBusy = (value: boolean) => {if (value) read.invalidate(); setDockBusy(value)}
  const onReport = (value: DockReport) => read.setData(value)
  const scan = <LoadBoundary ready={read.ready} error={read.error} retry={read.reload}><ScanUpdate key={instance} instance={instance} report={report} locked={dockBusy} onReport={onReport} onBusy={onBusy}/></LoadBoundary>
  if (scanOnly) return <div className="mind-calculator fleet-analysis"><PageTitle title={t('Task.DockScan.name')} actions={<Button variant="outline" disabled={busy || connection !== 'ready'} onClick={() => read.reload()}>{ui('mind.reload')}</Button>}/>{scan}</div>
  if (value === 'scan') return <Navigate to={`/i/${encodeURIComponent(instance)}/task/DockScan`} replace/>
  const title = unified ? t('Menu.FleetManagement.name') : ui('analysis.title')
  const tabs = [
    ...(unified ? [{id: 'info', label: t('Task.FleetInfo.name')}, {id: 'rotation', label: ui('rotation.title')}, {id: 'training', label: ui('training.title')}, {id: 'equipment', label: ui('fleetEquipment.title')}] : []),
    {id: 'technology', label: ui('analysis.technology')}, {id: 'mind', label: ui('analysis.mind')}, {id: 'data', label: ui('analysis.data')},
  ]
  return <div className="mind-calculator fleet-analysis"><PageTitle title={title}/>
    <Tabs value={tab} onValueChange={value => setParams({tab: value}, {replace: true})}>
    <div className="statistics-toolbar-row"><TabsList wrap aria-label={title}>{tabs.map(({id, label}) => <TabsTrigger key={id} value={id} disabled={busy}>{label}</TabsTrigger>)}</TabsList></div>
    <TabsContent value={tab}>
      {tab === 'info' && <FleetInfoPage key={instance}/>}
      {tab === 'rotation' && <FleetRotation key={instance}/>}
      {tab === 'training' && <FleetTraining key={instance}/>}
      {tab === 'equipment' && <FleetEquipment key={instance}/>}
      {tab === 'data' && <FleetLedger key={instance} instance={instance} report={report} reportError={read.error} retryReport={read.reload} locked={dockBusy} onReport={onReport} onBusy={onBusy}/>}
      {tab === 'technology' && <FleetTechnology key={instance} reloadRef={technologyReload} busy={technologyBusy} onBusy={setTechnologyBusy}/>}
      {tab === 'mind' && <MindCalculator key={instance} report={report} reportError={read.error} onRefresh={read.reload}/>}
    </TabsContent>
    </Tabs>
  </div>
}
