/**
 * @fileoverview 调度器的任务计划与状态分组。
 */

import { useLayoutEffect, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ChevronRight, CirclePlay, Hourglass, ListTodo } from 'lucide-react'
import type { Overview } from '../api/types'
import { api } from '../api/client'
import { useApp } from '../app/context'
import { RunNowMenu } from './RunNowMenu'
import { ContextMenu, type ContextMenuItem } from './ContextMenu'
import {FleetVirtualList, VIRTUAL_LIST_MIN_ITEMS} from '../pages/FleetVirtualViews'

/** NextRun 的出厂默认值：所有任务共用，落在过去，
 *  调度器下一轮扫描就把它当待运行任务——「清空下一次运行时间」的等价写法。 */
const IMMEDIATE_NEXT_RUN = '2020-01-01 00:00:00'

type QueueTask = Overview['tasks'][number]
const groupIcons = {running: CirclePlay, pending: ListTodo, waiting: Hourglass}

/** 条目位置。用布局坐标：它不含脚本正在写的 transform，
 *  动画没停时也能读到真实位置。 */
type Box = {left: number; top: number}

/** 条目位置与尺寸。条目被移除后，靠它才能在原地画出一份等大的副本。 */
type Placement = Box & {width: number; height: number}

/** 条目在文档里的布局坐标：沿 offsetParent 链累加到 body，
 *  谁当 offsetParent 都得到同一套数值；动画未结束时读到的仍是真实落点。 */
function documentBox(node: HTMLElement) {
  let left = 0
  let top = 0
  for (let step: HTMLElement | null = node; step; step = step.offsetParent as HTMLElement | null) {
    left += step.offsetLeft
    top += step.offsetTop
    if (step === document.body) break
  }
  return {left, top}
}

/** 一次渲染前后同一条目发生位移时的起止偏移；不足 1px 的抖动不算移动。
 *  返回空表示不必为这条播动画。 */
export function movedBy(before: Box | undefined, after: Box) {
  if (!before) return null
  const dx = before.left - after.left
  const dy = before.top - after.top
  if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return null
  return {dx, dy}
}

/**
 * 任务计划按运行中、待运行、等待中的顺序展示，简约主题为每种状态提供独立区块。
 *
 * 条目显示任务名、下次执行时间与状态文字。时间只写值不带「执行时间：」前缀，
 * 运行中的任务同样把时间列出来（只标状态的话就看不出它排在什么时候）。
 * 合并列表中，运行状态文字带三点呼吸与扫光。
 *
 * 条目同处一个容器，状态变化时能被测到位置变化并连续平移过去。
 * 容器的高度用补间兑现，离开的条目在原地收缩塌陷，插入的条目自中心放大。
 */
export function TaskQueue({instance, data, onData}: {instance: string; data?: Overview; onData?: (data: Overview) => void}) {
  const {t, ui, notify, theme} = useApp()
  const grouped = theme === 'minimal'
  const virtualized = (data?.tasks.length ?? 0) >= VIRTUAL_LIST_MIN_ITEMS
  const navigate = useNavigate()
  const positions = useRef(new Map<string, Placement>())
  const known = useRef(new Set<string>())
  const list = useRef<HTMLDivElement>(null)
  const heights = useRef(new Map<string, number>())
  const snapshots = useRef(new Map<string, HTMLElement>())
  const synced = useRef(false)
  const host = useRef<HTMLDivElement | null>(null)

  useLayoutEffect(() => {
    const container = list.current
    if (!container || grouped || virtualized) {
      synced.current = false
      return
    }
    // 容器被换掉时，先前的记账对新节点作废，重新建基准。
    const fresh = !synced.current || host.current !== container
    synced.current = true
    host.current = container
    if (fresh) {
      known.current.clear()
      heights.current.clear()
    }
    const previous = fresh ? new Map<string, Placement>() : positions.current
    const next = new Map<string, Placement>()
    const moving: {element: HTMLElement; state: string; dx: number; dy: number}[] = []
    const arrived: HTMLElement[] = []
    const bodies: HTMLElement[] = []
    // 条目只在列表内部移动，位移不会超过列表自身尺寸。
    const span = {w: container.offsetWidth, h: container.offsetHeight}
    // 减去容器自身的位置，条目坐标即与容器相对，整页位移不会算成条目在动。
    const origin = documentBox(container)
    for (const body of container.querySelectorAll<HTMLElement>('.rail-queue-body')) {
      bodies.push(body)
      const state = body.closest('.rail-queue-group')?.className.split(' ').pop() ?? ''
      for (const element of body.querySelectorAll<HTMLElement>('[data-task]')) {
        // 键带上组名：同一条目换组后是另一个节点，位置按组分别记账。
        const key = `${state}/${element.dataset.task}`
        const box = documentBox(element)
        const after = {left: box.left - origin.left, top: box.top - origin.top, width: element.offsetWidth, height: element.offsetHeight}
        // 这一轮结束后元素可能已被移除，动画要用它当替身。
        snapshots.current.set(key, element.cloneNode(true) as HTMLElement)
        next.set(key, after)
        const shift = movedBy(previous.get(key), after)
        if (shift && Math.abs(shift.dx) <= span.w && Math.abs(shift.dy) <= span.h) moving.push({element, state, ...shift})
      }
    }
    const departed: {key: string; box: Placement}[] = []
    for (const [key, box] of previous) {
      if (!next.has(key)) departed.push({key, box})
    }
    for (const element of container.querySelectorAll<HTMLElement>('[data-task]')) {
      const state = element.closest('.rail-queue-group')?.className.split(' ').pop() ?? ''
      if (!known.current.has(`${state}/${element.dataset.task}`)) arrived.push(element)
    }
    for (const key of next.keys()) known.current.add(key)
    // 首次记录只建立基准，不播动画。
    positions.current = next
    // 正在塌陷的分组只播塌陷动画。
    const collapsing = new Set(departed.map(({key}) => key.split('/')[0]))
    if (fresh || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    // 组的挤压缩放：高度骤变会让下方内容瞬移，补间后容器不再跳。
    for (const body of bodies) {
      const state = body.closest('.rail-queue-group')?.className.split(' ').pop() ?? ''
      const target = body.offsetHeight
      const seen = heights.current.get(state)
      // 动画中途量到的 offsetHeight 是中间值，取两者较大者当起点。
      const from = seen === undefined ? undefined : Math.max(seen, target)
      heights.current.set(state, target)
      if (from === undefined || from === target || collapsing.has(state)) continue
      body.animate([{height: `${from}px`}, {height: `${target}px`}], {duration: 260, easing: 'cubic-bezier(.22, .61, .36, 1)'})
    }
    for (const {element, state, dx, dy} of moving) {
      if (collapsing.has(state)) continue
      element.animate(
        [{transform: `translate(${dx}px, ${dy}px)`}, {transform: 'none'}],
        {duration: 320, easing: 'cubic-bezier(.22, .61, .36, 1)'},
      )
    }
    // 插入：在腾出的空位中心自小放大。
    for (const element of arrived) {
      element.animate(
        [{opacity: 0, transform: 'scale(.72)'}, {opacity: 1, transform: 'none'}],
        {duration: 260, easing: 'cubic-bezier(.22, .61, .36, 1)'},
      )
    }
    // 移除：把副本送回原位收缩塌陷；它塌掉的就是腾出的那段高度。
    for (const {key} of departed) {
      const source = snapshots.current.get(key)
      const state = key.split('/')[0] ?? ''
      const body = container.querySelector<HTMLElement>(`.rail-queue-group.${state} .rail-queue-body`)
      const target = heights.current.get(state)
      if (!source || !body || target === undefined) continue
      const gap = Number.parseFloat(getComputedStyle(body).rowGap) || 0
      // 这一组的高度由「目标值 + 离场条目」收缩到目标值。
      body.animate([{height: `${target + source.offsetHeight + gap}px`}, {height: `${target}px`}], {duration: 260, easing: 'cubic-bezier(.22, .61, .36, 1)'})
      source.style.pointerEvents = 'none'
      body.appendChild(source)
      const animation = source.animate(
        [{opacity: 1, transform: 'scale(1)', height: `${source.offsetHeight}px`, marginBottom: `${gap}px`, offset: 0},
         {opacity: 0, transform: 'scale(.86)', height: `${source.offsetHeight}px`, marginBottom: `${gap}px`, offset: .4},
         {opacity: 0, transform: 'scale(.86)', height: '0px', marginBottom: '0px', offset: 1}],
        {duration: 260, easing: 'cubic-bezier(.22, .61, .36, 1)'},
      )
      animation.finished.then(() => source.remove()).catch(() => source.remove())
    }
  }, [data, grouped, virtualized])

  const labels = {
    running: ui('scheduler.running'),
    pending: ui('scheduler.pending'),
    waiting: ui('scheduler.waiting'),
  }
  // 各组保留后端给出的优先级顺序。
  const groups = (['running', 'pending', 'waiting'] as const).map(state => ({
    state,
    tasks: (data?.tasks ?? []).filter(task => task.state === state),
  }))
  const tasks = groups.flatMap(group => group.tasks)

  /** 右键菜单：打开配置页与立刻运行（运行中的条目不用再催）。
   *  「立刻运行」不是直接执行，而是把下一次运行时间清空回落到默认值，
   *  调度器下一轮扫描就排它——与配置页里清空该字段同一条路径。 */
  const menuItems = (task: QueueTask): ContextMenuItem[] => [
    {label: ui('queue.openConfig'), run: () => navigate(`/i/${instance}/task/${task.name}`)},
    {label: ui('task.runNow'), disabled: task.state === 'running', run: () => void runNow(task.name)},
  ]

  /** 把 NextRun 写回默认值并立刻刷新列表；后端校验只认合法日期，
   *  所以这里提交的是「清空后自动回落」的那个默认值。 */
  async function runNow(task: string) {
    try {
      await api.request('config.patch', {instance, changes: [{path: `${task}.Scheduler.NextRun`, value: IMMEDIATE_NEXT_RUN}]})
      notify(ui('queue.runNowDone'))
      onData?.(await api.request('overview.get', {instance}))
    } catch (error) {
      notify((error as Error).message, true)
    }
  }

  function renderTask(task: QueueTask) {
    const nextRun = task.nextRun?.replace('T', ' ').trim()
    return <ContextMenu key={task.name} items={menuItems(task)}><Link data-task={task.name}
      className={grouped ? 'rail-task-item' : `rail-task-item ${task.state}`}
      to={`/i/${instance}/task/${task.name}`}>
      <div className="rail-task-main">
        <strong>{t(`Task.${task.name}.name`)}</strong>
        {nextRun && <small>{nextRun}</small>}
      </div>
      {grouped ? <span className="sr-only">{labels[task.state]}</span> : (
        <span className={`rail-task-state ${task.state}`}>
          {task.state === 'running' && <span className="thinking-dots" aria-hidden="true"><i/><i/><i/></span>}
          <span className="state-label">{labels[task.state]}</span>
        </span>
      )}
      <ChevronRight size={13}/>
    </Link></ContextMenu>
  }

  const renderTasks = (items: QueueTask[], label: string) => <div className="rail-queue-body">
    <FleetVirtualList items={items} getKey={task => task.name} rowHeight={54} gap={grouped ? 0 : 6}
      label={label} className="rail-queue-window" anchorTo="start" renderItem={renderTask}/>
  </div>

  return <div key={grouped ? 'grouped' : 'flat'} className="rail-task-list" ref={list}>
    {tasks.length > 0 ? (
      <>
        <div className="rail-task-heading">
          <strong>{ui('scheduler.plan')}</strong>
          <span>{tasks.length}</span>
          <RunNowMenu instance={instance} tasks={tasks}/>
        </div>
        {grouped ? groups.map(({state, tasks}) => {
          const Icon = groupIcons[state]
          return <section className="rail-queue-group rail-queue-section" key={state} aria-label={labels[state]}>
            <div className="rail-queue-heading">
              <h3><Icon size={16} aria-hidden="true"/>{labels[state]}</h3>
              <span>{tasks.length}</span>
            </div>
            {tasks.length > 0 && renderTasks(tasks, labels[state])}
          </section>
        }) : (
          <section className="rail-queue-group tasks" aria-label={ui('scheduler.plan')}>
            {renderTasks(tasks, ui('scheduler.plan'))}
          </section>
        )}
      </>
    ) : <div className="rail-empty">{ui('scheduler.noEnabled')}</div>}
  </div>
}
