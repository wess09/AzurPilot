/**
 * @fileoverview 顶栏多实例平铺标签页组件。
 */

import { matchPath, useLocation, useNavigate, useParams } from 'react-router-dom'
import { AlertTriangle, LoaderCircle, Play, Plus, Square, Trash2, X } from 'lucide-react'
import { useLayoutEffect, useRef, useState, type ComponentType } from 'react'
import { defaultRangeExtractor, useVirtualizer } from '@tanstack/react-virtual'
import { api } from '../api/client'
import { useApp, useConnection } from '../app/context'
import { editor } from '../config/editors'
import type { Status } from '../api/types'
import type { UiKey } from '../i18n'
import { ErrorBox, Modal } from './ui'
import { VIRTUAL_LIST_MIN_ITEMS } from '../pages/FleetVirtualViews'

type StatusIconProps = {className?: string; size?: number; 'aria-hidden'?: boolean | 'true' | 'false'}
type StatusIconType = ComponentType<StatusIconProps>

/** 运行中状态的静态圆角三角形图标（与待命圆点同级体量，不触发逐帧动画重绘）。 */
function StatusRunning({className, size = 14, ...props}: StatusIconProps) {
  return <svg
    className={`lucide lucide-play ${className ?? ''}`}
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="currentColor"
    aria-hidden="true"
    {...props}
  >
    <path d="M7.5 6.5a1.5 1.5 0 0 1 2.26-1.29l9.2 5.5a1.5 1.5 0 0 1 0 2.58l-9.2 5.5A1.5 1.5 0 0 1 7.5 17.5z" />
  </svg>
}

/** 待命状态的小圆点图标。 */
function StatusDot({className, size = 14, ...props}: StatusIconProps) {
  return <svg
    className={`lucide lucide-dot ${className ?? ''}`}
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="currentColor"
    aria-hidden="true"
    {...props}
  >
    <circle cx="12" cy="12" r="5" />
  </svg>
}

/** 图标随状态换：运行用静态三角形，更新用圆弧加载，出错与停下的静态。 */
const STATUS_ICON: Record<Status, StatusIconType> = {
  running: StatusRunning,
  updating: LoaderCircle,
  error: AlertTriangle,
  stopped: StatusDot,
}

/** 悬停提示用的状态文案。 */
const STATUS_LABEL: Record<Status, UiKey> = {
  running: 'status.running',
  updating: 'status.updating',
  error: 'status.error',
  stopped: 'status.stopped',
}

/** 实例分页条：在顶栏横向滚动，一点即切，不用展开下拉。 */
export function InstanceTabs({onCreate}: {onCreate: () => void}) {
  const {instances, ui} = useApp()
  const connection = useConnection()
  const {instance} = useParams()
  const navigate = useNavigate()
  const {pathname} = useLocation()
  // 标签跳到目标实例的同一页型；从全局页面切入时落到总览。
  const suffix = matchPath('/i/:instance/*', pathname)?.params['*'] || 'overview'
  const [pendingDelete, setPendingDelete] = useState<string>()
  const [focused, setFocused] = useState<string | null>(null)
  const tabs = useRef<HTMLDivElement>(null)
  const activeTab = useRef<HTMLButtonElement>(null)
  const jump = (name: string) => { if (name !== instance) navigate(`/i/${encodeURIComponent(name)}/${suffix}`) }
  const virtualized = instances.length >= VIRTUAL_LIST_MIN_ITEMS
  const activeIndex = instances.findIndex(item => item.name === instance)
  const focusedIndex = focused === '' ? instances.length : instances.findIndex(item => item.name === focused)
  const virtualizer = useVirtualizer<HTMLDivElement, HTMLButtonElement>({
    count: instances.length + 1, horizontal: true, enabled: virtualized, overscan: 2, gap: 1,
    getScrollElement: () => tabs.current, getItemKey: index => instances[index]?.name ?? '',
    estimateSize: index => index === instances.length ? 38 : 136,
    rangeExtractor: range => {
      const indexes = defaultRangeExtractor(range)
      if (focusedIndex >= 0 && !indexes.includes(focusedIndex)) indexes.push(focusedIndex)
      return indexes.sort((a, b) => a - b)
    },
    useFlushSync: false, useAnimationFrameWithResizeObserver: true,
  })

  useLayoutEffect(() => {
    if (virtualized) {
      if (activeIndex >= 0) virtualizer.scrollToIndex(activeIndex, {align: 'auto'})
      return
    }
    if (!tabs.current || !activeTab.current) return
    const track = tabs.current.getBoundingClientRect()
    const tab = activeTab.current.getBoundingClientRect()
    if (tab.left < track.left) tabs.current.scrollLeft += tab.left - track.left
    if (tab.right > track.right) tabs.current.scrollLeft += tab.right - track.right
  }, [instance, instances.length, activeIndex, virtualized, virtualizer])

  function renderTab(index: number, start?: number) {
    const item = instances[index]
    const position = start === undefined ? undefined : {transform: `translateX(${start}px)`}
    if (!item) return <button key="" type="button" className="instance-tab-create" aria-label={ui('instance.create')}
      title={ui('instance.create')} disabled={connection !== 'ready'} onClick={onCreate} data-index={start === undefined ? undefined : index}
      style={position} ref={virtualized ? virtualizer.measureElement : undefined} onFocus={() => setFocused('')}><Plus size={15}/></button>
    const StatusIcon = STATUS_ICON[item.status]
    const current = item.name === instance
    const hint = [item.name, ui(STATUS_LABEL[item.status]), item.currentTask].filter(Boolean).join(' · ')
    return <button
      key={item.name}
      ref={virtualized ? virtualizer.measureElement : current ? activeTab : undefined}
      type="button"
      role="tab"
      aria-label={item.name}
      aria-selected={current}
      className={`instance-tab ${item.status}${current ? ' current' : ''}`}
      title={hint}
      data-index={start === undefined ? undefined : index}
      style={position}
      onFocus={() => setFocused(item.name)}
      onClick={() => jump(item.name)}
    >
      <span className="instance-tab-cell">
        <StatusIcon className="instance-tab-icon" size={14} aria-hidden="true"/>
        <SchedulerToggle name={item.name} status={item.status}/>
      </span>
      <span className="instance-tab-name">{item.name}</span>
      <span className="instance-tab-cell instance-tab-remove" role="button" tabIndex={-1} aria-label={`${ui('instance.delete')} · ${ui('instance.rightClick')}`} title={`${ui('instance.delete')} · ${ui('instance.rightClick')}`} onContextMenu={event => { event.preventDefault(); setPendingDelete(item.name) }}><X size={13} aria-hidden="true"/></span>
    </button>
  }

  return <div className="instance-tabs" ref={tabs} role="tablist" aria-label={ui('nav.instanceTabs')}
    onBlur={event => {if (!event.currentTarget.contains(event.relatedTarget)) setFocused(null)}}>
    {virtualized ? <div className="instance-tabs-track" style={{width: virtualizer.getTotalSize()}}>
      {virtualizer.getVirtualItems().map(tab => renderTab(tab.index, tab.start))}
    </div> : <>{instances.map((_, index) => renderTab(index))}{renderTab(instances.length)}</>}
    {pendingDelete && <DeleteInstance name={pendingDelete} onClose={() => setPendingDelete(undefined)}/>}
  </div>
}

/** 标签页左侧状态格：平时显示运行状态，悬停换成该实例的启停按钮。 */
function SchedulerToggle({name, status}: {name: string; status: Status}) {
  const connection = useConnection()
  const {notify, ui} = useApp()
  const [busy, setBusy] = useState(false)
  const running = status === 'running'
  // 更新中的实例不接受就地启停。
  const usable = connection === 'ready' && !busy && status !== 'updating'

  async function toggle(event: React.MouseEvent) {
    event.preventDefault()
    if (!usable) return
    setBusy(true)
    try {
      // 与调度器卡片同一道落盘屏障。
      if (!running) await editor(`config:${name}`).settled()
      await api.request(running ? 'scheduler.stop' : 'scheduler.start', {instance: name})
      notify(running ? ui('scheduler.stoppedNotice') : ui('scheduler.started'))
    } catch (error) {
      notify((error as Error).message, true)
    } finally {
      setBusy(false)
    }
  }

  return <span
    className="instance-tab-power"
    role="button"
    tabIndex={-1}
    aria-label={`${running ? ui('scheduler.stop') : ui('scheduler.start')} · ${ui('instance.rightClick')}`}
    title={`${running ? ui('scheduler.stop') : ui('scheduler.start')} · ${ui('instance.rightClick')}`}
    onContextMenu={toggle}
  >{running ? <Square size={13} fill="currentColor" aria-hidden="true"/> : <Play size={13} fill="currentColor" aria-hidden="true"/>}</span>
}

/** 删除实例的三次确认：连点三次才真删，每次换一档提示文案与抖动幅度，末档转强调红。 */
const PROMPT_KEYS = ['instance.deletePrompt', 'instance.deletePrompt2', 'instance.deletePrompt3'] as const
function DeleteInstance({name, onClose}: {name: string; onClose: () => void}) {
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const connection = useConnection()
  const {instances, refresh, notify, ui} = useApp()
  const navigate = useNavigate()
  // 当前打开的是哪个实例 —— 决定删完落在哪一页。
  const {instance: routeInstance} = useParams()
  const current = routeInstance ?? ''

  async function remove() {
    setBusy(true); setError('')
    try {
      const config = await api.request('config.get', {instance: name})
      await api.request('instances.delete', {instance: name, revision: config.revision})
      // 删完就地换到邻近实例的运行总览：删自己则接前一个（没有前一个就接后一个），
      // 删别人则留在当前标签页。
      const order = instances.map(item => item.name)
      const at = order.indexOf(name)
      if (name === current) {
        const landing = order[at - 1] ?? order[at + 1]
        navigate(landing ? `/i/${encodeURIComponent(landing)}/overview` : '/configs', {replace: true})
      }
      await refresh(); onClose(); notify(ui('instance.backupNotice'))
    } catch (error) { setError((error as Error).message) } finally { setBusy(false) }
  }

  // 三次点击对应三档：警戒 → 危险 → 执行；前两下只推进档位。
  const phase = ['armed', 'danger', 'execute'][step]
  return <Modal title={ui('instance.delete')} onClose={onClose}><div className="form-stack">
    <p>{ui(PROMPT_KEYS[step] ?? PROMPT_KEYS[0], {name})}</p>
    {error && <ErrorBox message={error}/>}
    <button
      className={`button tab-delete-confirm ${phase}`}
      disabled={busy || connection !== 'ready'}
      onClick={() => step < 2 ? setStep(step + 1) : void remove()}
    ><Trash2 size={15}/>{busy ? ui('instance.deleting') : ui('instance.deleteConfirm')}</button>
  </div></Modal>
}
