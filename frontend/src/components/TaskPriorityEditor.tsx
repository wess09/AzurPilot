/**
 * @fileoverview 任务优先级块状拖拽排序组件。
 *
 * 支持手柄/整块指针拖拽（带边缘平滑自动滚动与顶部快速置顶/置底投放栏）、
 * 键盘抓取移动（Space/Enter 抓取、方向键与 Home/End 移位、Esc 取消）、
 * 单项一键置顶/上移/下移/置底、直接输入目标序号跳转、按本地化名称/分类搜索，
 * 以及切换原始文本模式。
 */

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowDown,
  ArrowDownToLine,
  ArrowUp,
  ArrowUpToLine,
  ChevronsDown,
  ChevronsUp,
  Code2,
  GripVertical,
  ListOrdered,
  LocateFixed,
  RotateCcw,
  Search,
  X,
} from 'lucide-react'
import { useApp } from '../app/context'
import {
  formatTaskPriority,
  getSchedulerTasks,
  getTaskCategoryMap,
  mergeTaskPriorityList,
  moveTask,
  slotToTargetIndex,
} from '../config/taskPriority'
import { AutoTextarea } from './AutoTextarea'

interface TaskPriorityEditorProps {
  id: string
  value: string
  defaultValue?: string
  disabled?: boolean
  label?: string
  invalid?: boolean
  onChange: (value: string) => void
}

type MoveAction = 'handle' | 'top' | 'up' | 'down' | 'bottom' | 'rank'

interface PendingFocus {
  task: string
  action: MoveAction
  scrollEdge?: 'top' | 'bottom'
}

interface ActiveDragState {
  pointerId: number
  task: string
  itemEl: HTMLElement
  handleEl: HTMLElement | null
  startX: number
  startY: number
  lastClientX: number
  lastClientY: number
  startScrollTop: number
  itemHeight: number
  started: boolean
  quickTarget: 'top' | 'bottom' | null
  targetIndex: number
  rafId: number
  lastFrameTime: number
}

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined'
    && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function pointInRect(x: number, y: number, rect: DOMRect | undefined): boolean {
  return Boolean(
    rect
    && rect.width > 0
    && rect.height > 0
    && x >= rect.left
    && x <= rect.right
    && y >= rect.top
    && y <= rect.bottom,
  )
}

export function TaskPriorityEditor({
  id,
  value,
  defaultValue,
  disabled,
  label,
  invalid,
  onChange,
}: TaskPriorityEditorProps) {
  const { schema, t, ui } = useApp()
  const [textMode, setTextMode] = useState(false)
  const [search, setSearch] = useState('')
  const [draggingTask, setDraggingTask] = useState<string | null>(null)
  const [quickDropHover, setQuickDropHover] = useState<'top' | 'bottom' | null>(null)
  const [grabbedTask, setGrabbedTask] = useState<string | null>(null)
  const [keyboardOrder, setKeyboardOrder] = useState<string[] | null>(null)
  const [editingRankTask, setEditingRankTask] = useState<string | null>(null)
  const [rankDraft, setRankDraft] = useState('')
  const [highlightedTask, setHighlightedTask] = useState<string | null>(null)
  const [announcement, setAnnouncement] = useState('')

  const listRef = useRef<HTMLOListElement>(null)
  const topDropRef = useRef<HTMLDivElement>(null)
  const bottomDropRef = useRef<HTMLDivElement>(null)
  const dragRef = useRef<ActiveDragState | null>(null)
  const pointerUsedOnHandleRef = useRef(false)
  const grabInitialRef = useRef<string[] | null>(null)
  const suppressBlurCommitRef = useRef(false)
  const pendingFlipRef = useRef<Map<string, DOMRect> | null>(null)
  const pendingFocusRef = useRef<PendingFocus | null>(null)
  const announceTimerRef = useRef<number | undefined>(undefined)
  const highlightTimerRef = useRef<number | undefined>(undefined)

  const schemaDefault = typeof schema?.args?.General?.YukikazeTaskManager?.TaskPriorityAdjustment?.value === 'string'
    ? schema.args.General.YukikazeTaskManager.TaskPriorityAdjustment.value
    : undefined
  const effectiveDefault = defaultValue ?? schemaDefault

  const schedulerTasks = useMemo(() => getSchedulerTasks(schema?.args), [schema?.args])
  const categories = useMemo(() => getTaskCategoryMap(schema?.menu, t), [schema?.menu, t])

  const tasks = useMemo(
    () => mergeTaskPriorityList(value, effectiveDefault, schedulerTasks),
    [value, effectiveDefault, schedulerTasks],
  )
  const defaultTasks = useMemo(
    () => mergeTaskPriorityList(effectiveDefault ?? value, effectiveDefault, schedulerTasks),
    [effectiveDefault, value, schedulerTasks],
  )

  const activeTasks = keyboardOrder ?? tasks
  const isDefaultOrder = tasks.length === defaultTasks.length
    && tasks.every((task, index) => task === defaultTasks[index])

  const translateTask = useCallback(
    (task: string) => (t ? t(`Task.${task}.name`) : task),
    [t],
  )

  const rankByTask = useMemo(() => {
    const map = new Map<string, number>()
    activeTasks.forEach((task, index) => map.set(task, index))
    return map
  }, [activeTasks])

  const normalizedQuery = search.trim().toLowerCase()
  const isFiltered = normalizedQuery.length > 0

  const visibleTasks = useMemo(() => {
    if (!isFiltered) return activeTasks
    return activeTasks.filter(task => {
      const displayName = translateTask(task).toLowerCase()
      const category = (categories[task] ?? '').toLowerCase()
      return displayName.includes(normalizedQuery)
        || category.includes(normalizedQuery)
        || task.toLowerCase().includes(normalizedQuery)
    })
  }, [activeTasks, categories, isFiltered, normalizedQuery, translateTask])

  const tasksRef = useRef(activeTasks)
  tasksRef.current = activeTasks
  const isFilteredRef = useRef(isFiltered)
  isFilteredRef.current = isFiltered
  const quickDropHoverRef = useRef<'top' | 'bottom' | null>(null)

  const setQuickHoverSync = useCallback((next: 'top' | 'bottom' | null) => {
    if (quickDropHoverRef.current === next) return
    quickDropHoverRef.current = next
    setQuickDropHover(next)
  }, [])

  const announce = useCallback((message: string, delayMs = 180) => {
    if (typeof window === 'undefined') return
    if (announceTimerRef.current !== undefined) window.clearTimeout(announceTimerRef.current)
    setAnnouncement('')
    announceTimerRef.current = window.setTimeout(() => {
      setAnnouncement(message)
      announceTimerRef.current = undefined
    }, delayMs)
  }, [])

  const flashTask = useCallback((task: string) => {
    if (typeof window === 'undefined') return
    if (highlightTimerRef.current !== undefined) window.clearTimeout(highlightTimerRef.current)
    setHighlightedTask(task)
    highlightTimerRef.current = window.setTimeout(() => {
      setHighlightedTask(current => (current === task ? null : current))
      highlightTimerRef.current = undefined
    }, 1600)
  }, [])

  useEffect(() => () => {
    if (typeof window !== 'undefined') {
      if (announceTimerRef.current !== undefined) window.clearTimeout(announceTimerRef.current)
      if (highlightTimerRef.current !== undefined) window.clearTimeout(highlightTimerRef.current)
    }
    document.documentElement.classList.remove('is-priority-dragging')
  }, [])

  /** 记录当前可见块的屏幕坐标，供提交重排后的 FLIP 平移动画使用。 */
  const captureRects = useCallback((overrideTask?: string, overrideRect?: DOMRect) => {
    const list = listRef.current
    if (!list || prefersReducedMotion()) return null
    const map = new Map<string, DOMRect>()
    for (const element of list.querySelectorAll<HTMLElement>('li[data-task]')) {
      const key = element.dataset.task
      if (!key) continue
      if (key === overrideTask && overrideRect) {
        map.set(key, overrideRect)
      } else {
        element.getAnimations?.().forEach(animation => animation.finish())
        map.set(key, element.getBoundingClientRect())
      }
    }
    return map
  }, [])

  /** 重排渲染后恢复焦点、滚动可见性并执行 FLIP 过渡。 */
  useLayoutEffect(() => {
    const list = listRef.current
    const focusReq = pendingFocusRef.current
    const beforeRects = pendingFlipRef.current
    pendingFocusRef.current = null
    pendingFlipRef.current = null

    if (list && focusReq) {
      if (focusReq.scrollEdge === 'top') {
        list.scrollTop = 0
      } else if (focusReq.scrollEdge === 'bottom') {
        list.scrollTop = list.scrollHeight
      }
      const row = Array.from(list.querySelectorAll<HTMLElement>('li[data-task]'))
        .find(el => el.dataset.task === focusReq.task)
      if (row) {
        if (!focusReq.scrollEdge) {
          row.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
        }
        let targetControl: HTMLElement | null = null
        if (focusReq.action === 'handle') {
          targetControl = row.querySelector<HTMLElement>('.task-priority-handle')
        } else if (focusReq.action === 'rank') {
          targetControl = row.querySelector<HTMLElement>('.task-priority-rank-input')
        } else {
          const preferred = row.querySelector<HTMLButtonElement>(`[data-move-action="${focusReq.action}"]`)
          if (preferred && !preferred.disabled) {
            targetControl = preferred
          } else {
            const fallbackAction = (focusReq.action === 'top' || focusReq.action === 'up') ? 'down' : 'up'
            targetControl = row.querySelector<HTMLButtonElement>(`[data-move-action="${fallbackAction}"]:not(:disabled)`)
              ?? row.querySelector<HTMLElement>('.task-priority-handle')
          }
        }
        targetControl?.focus({ preventScroll: true })
      }
    }
    suppressBlurCommitRef.current = false

    if (!list || !beforeRects || prefersReducedMotion()) return
    for (const element of list.querySelectorAll<HTMLElement>('li[data-task]')) {
      const key = element.dataset.task
      if (!key) continue
      const before = beforeRects.get(key)
      if (!before) continue
      const after = element.getBoundingClientRect()
      const dx = before.left - after.left
      const dy = before.top - after.top
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue
      element.animate?.(
        [{ translate: `${dx}px ${dy}px` }, { translate: '0px 0px' }],
        { duration: 180, easing: 'cubic-bezier(0.22, 1, 0.36, 1)' },
      )
    }
  }, [activeTasks, search])

  const commitReorder = useCallback(
    (
      nextTasks: string[],
      movedTask: string,
      targetIndex: number,
      focus?: PendingFocus,
      beforeRects?: Map<string, DOMRect> | null,
    ) => {
      pendingFlipRef.current = beforeRects ?? null
      if (focus) pendingFocusRef.current = focus
      onChange(formatTaskPriority(nextTasks))
      flashTask(movedTask)
      announce(
        ui('priority.announcedMoved', {
          name: translateTask(movedTask),
          rank: targetIndex + 1,
          total: nextTasks.length,
        }),
        focus ? 380 : 140,
      )
    },
    [announce, flashTask, onChange, translateTask, ui],
  )

  const handleMoveButton = useCallback(
    (task: string, fromIndex: number, toIndex: number, action: MoveAction) => {
      if (disabled) return
      const clamped = Math.max(0, Math.min(activeTasks.length - 1, toIndex))
      if (clamped === fromIndex) return
      const rects = captureRects()
      const next = moveTask(activeTasks, fromIndex, clamped)
      const scrollEdge = !isFiltered
        ? (action === 'top' ? 'top' : action === 'bottom' ? 'bottom' : undefined)
        : undefined
      commitReorder(next, task, clamped, { task, action, scrollEdge }, rects)
    },
    [activeTasks, captureRects, commitReorder, disabled, isFiltered],
  )

  const handleResetDefault = useCallback(() => {
    if (disabled || isDefaultOrder) return
    const rects = captureRects()
    pendingFlipRef.current = rects
    setGrabbedTask(null)
    setKeyboardOrder(null)
    grabInitialRef.current = null
    onChange(formatTaskPriority(defaultTasks))
    announce(ui('priority.announcedReset', { total: defaultTasks.length }))
  }, [announce, captureRects, defaultTasks, disabled, isDefaultOrder, onChange, ui])

  const clearListDropMarker = useCallback(() => {
    const list = listRef.current
    if (!list) return
    delete list.dataset.drop
    list.style.removeProperty('--drop-x')
    list.style.removeProperty('--drop-y')
    list.style.removeProperty('--drop-w')
  }, [])

  const updateDragFrame = useCallback((state: ActiveDragState) => {
    const list = listRef.current
    if (!list) return

    const dy = (state.lastClientY - state.startY) + (list.scrollTop - state.startScrollTop)
    state.itemEl.style.translate = `0px ${dy}px`

    const topRect = topDropRef.current?.getBoundingClientRect()
    const bottomRect = bottomDropRef.current?.getBoundingClientRect()
    const allTasks = tasksRef.current
    const fromGlobal = allTasks.indexOf(state.task)
    if (fromGlobal < 0) return

    if (pointInRect(state.lastClientX, state.lastClientY, topRect)) {
      state.quickTarget = 'top'
      state.targetIndex = 0
      clearListDropMarker()
      setQuickHoverSync('top')
      return
    }
    if (pointInRect(state.lastClientX, state.lastClientY, bottomRect)) {
      state.quickTarget = 'bottom'
      state.targetIndex = Math.max(0, allTasks.length - 1)
      clearListDropMarker()
      setQuickHoverSync('bottom')
      return
    }

    state.quickTarget = null
    setQuickHoverSync(null)

    const listRect = list.getBoundingClientRect()
    const clampedY = Math.max(listRect.top, Math.min(listRect.bottom, state.lastClientY))
    const contentY = (clampedY - listRect.top - list.clientTop) + list.scrollTop

    const items = Array.from(list.querySelectorAll<HTMLElement>('li[data-task]'))
    if (items.length === 0) {
      state.targetIndex = fromGlobal
      clearListDropMarker()
      return
    }

    let slot = items.length
    for (let index = 0; index < items.length; index += 1) {
      const el = items[index]!
      const midpoint = el.offsetTop + el.offsetHeight / 2
      if (contentY < midpoint) {
        slot = index
        break
      }
    }

    const visibleIds = items.map(el => el.dataset.task ?? '')
    const fromVisible = visibleIds.indexOf(state.task)
    if (fromVisible >= 0 && (slot === fromVisible || slot === fromVisible + 1)) {
      state.targetIndex = fromGlobal
      clearListDropMarker()
      return
    }

    if (!isFilteredRef.current) {
      state.targetIndex = slotToTargetIndex(fromGlobal, slot, allTasks.length)
    } else {
      const withoutMoved = allTasks.filter(item => item !== state.task)
      if (slot < visibleIds.length) {
        const anchor = visibleIds[slot]!
        const anchorIdx = withoutMoved.indexOf(anchor)
        state.targetIndex = anchorIdx >= 0 ? anchorIdx : fromGlobal
      } else {
        const lastVisible = visibleIds[visibleIds.length - 1]
        const lastIdx = lastVisible ? withoutMoved.indexOf(lastVisible) : -1
        state.targetIndex = lastIdx >= 0 ? lastIdx + 1 : fromGlobal
      }
    }

    const prevEl = slot > 0 ? items[slot - 1] : undefined
    const nextEl = slot < items.length ? items[slot] : undefined
    const refEl = nextEl ?? prevEl ?? items[0]!
    const markerY = prevEl && nextEl
      ? (prevEl.offsetTop + prevEl.offsetHeight + nextEl.offsetTop) / 2
      : nextEl
        ? Math.max(4, nextEl.offsetTop - 4)
        : prevEl
          ? prevEl.offsetTop + prevEl.offsetHeight + 4
          : 4

    list.dataset.drop = 'active'
    list.style.setProperty('--drop-x', `${refEl.offsetLeft}px`)
    list.style.setProperty('--drop-y', `${markerY}px`)
    list.style.setProperty('--drop-w', `${refEl.offsetWidth}px`)
  }, [clearListDropMarker, setQuickHoverSync])

  const cleanupDragVisuals = useCallback((state: ActiveDragState) => {
    if (state.rafId) cancelAnimationFrame(state.rafId)
    state.itemEl.style.removeProperty('translate')
    delete state.itemEl.dataset.dragging
    document.documentElement.classList.remove('is-priority-dragging')
    clearListDropMarker()
    setQuickHoverSync(null)
    setDraggingTask(null)
  }, [clearListDropMarker, setQuickHoverSync])

  const beginPointerSession = useCallback(
    (
      event: React.PointerEvent<HTMLElement>,
      task: string,
      immediate: boolean,
    ) => {
      if (disabled || event.button !== 0 || dragRef.current) return
      const list = listRef.current
      const itemEl = event.currentTarget.closest<HTMLElement>('li[data-task]')
      if (!list || !itemEl) return
      const handleEl = itemEl.querySelector<HTMLElement>('.task-priority-handle')
      const allTasks = tasksRef.current
      const fromIndex = allTasks.indexOf(task)
      if (fromIndex < 0) return

      if (grabbedTask) {
        setGrabbedTask(null)
        setKeyboardOrder(null)
        grabInitialRef.current = null
      }

      const state: ActiveDragState = {
        pointerId: event.pointerId,
        task,
        itemEl,
        handleEl,
        startX: event.clientX,
        startY: event.clientY,
        lastClientX: event.clientX,
        lastClientY: event.clientY,
        startScrollTop: list.scrollTop,
        itemHeight: itemEl.offsetHeight || 42,
        started: false,
        quickTarget: null,
        targetIndex: fromIndex,
        rafId: 0,
        lastFrameTime: 0,
      }
      dragRef.current = state

      const activate = () => {
        if (state.started) return
        state.started = true
        for (const el of list.querySelectorAll<HTMLElement>('li[data-task]')) {
          el.getAnimations?.().forEach(animation => animation.finish())
        }
        window.getSelection?.()?.removeAllRanges?.()
        itemEl.dataset.dragging = 'true'
        document.documentElement.classList.add('is-priority-dragging')
        setDraggingTask(task)
        try {
          handleEl?.setPointerCapture?.(state.pointerId)
        } catch { /* 非实机指针事件（如合成测试事件）忽略捕获异常。 */ }

        const stepAutoScroll = (now: number) => {
          if (dragRef.current !== state) return
          const dt = state.lastFrameTime ? Math.min(0.05, (now - state.lastFrameTime) / 1000) : 0.016
          state.lastFrameTime = now
          const container = listRef.current
          if (container && state.quickTarget === null) {
            const rect = container.getBoundingClientRect()
            const edgeZone = Math.max(44, Math.min(state.itemHeight * 1.2, rect.height / 3))
            let velocity = 0
            if (state.lastClientY < rect.top + edgeZone && container.scrollTop > 0) {
              const ratio = Math.min(2.4, (rect.top + edgeZone - state.lastClientY) / edgeZone)
              velocity = -ratio * 760
            } else if (
              state.lastClientY > rect.bottom - edgeZone
              && container.scrollTop + container.clientHeight < container.scrollHeight
            ) {
              const ratio = Math.min(2.4, (state.lastClientY - (rect.bottom - edgeZone)) / edgeZone)
              velocity = ratio * 760
            }
            if (velocity !== 0) {
              const prevScroll = container.scrollTop
              container.scrollTop += velocity * dt
              if (container.scrollTop !== prevScroll) {
                updateDragFrame(state)
              }
            }
          }
          state.rafId = requestAnimationFrame(stepAutoScroll)
        }
        state.rafId = requestAnimationFrame(stepAutoScroll)
        updateDragFrame(state)
      }

      const finish = (cancelled: boolean) => {
        if (dragRef.current !== state) return
        dragRef.current = null
        document.removeEventListener('pointermove', onPointerMove)
        document.removeEventListener('pointerup', onPointerUp)
        document.removeEventListener('pointercancel', onPointerCancel)
        document.removeEventListener('keydown', onKeyDown, true)

        if (!state.started) return

        const releasedRect = state.itemEl.getBoundingClientRect()
        const currentTasks = tasksRef.current
        const originIndex = currentTasks.indexOf(state.task)
        const targetIndex = state.targetIndex
        const quickEdge = state.quickTarget

        cleanupDragVisuals(state)

        if (cancelled || originIndex < 0) {
          if (cancelled && originIndex >= 0) {
            state.itemEl.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
            announce(
              ui('priority.announcedCancelled', {
                name: translateTask(state.task),
                rank: originIndex + 1,
              }),
            )
          }
          return
        }

        if (targetIndex !== originIndex) {
          const rects = captureRects(state.task, releasedRect)
          const next = moveTask(currentTasks, originIndex, targetIndex)
          const scrollEdge = !isFilteredRef.current ? (quickEdge ?? undefined) : undefined
          commitReorder(
            next,
            state.task,
            targetIndex,
            { task: state.task, action: 'handle', scrollEdge },
            rects,
          )
        }
      }

      const onPointerMove = (moveEvent: PointerEvent) => {
        if (moveEvent.pointerId !== state.pointerId) return
        state.lastClientX = moveEvent.clientX
        state.lastClientY = moveEvent.clientY
        if (!state.started) {
          if (
            Math.abs(moveEvent.clientY - state.startY) < 4
            && Math.abs(moveEvent.clientX - state.startX) < 4
          ) {
            return
          }
          activate()
        }
        moveEvent.preventDefault()
        updateDragFrame(state)
      }

      const onPointerUp = (upEvent: PointerEvent) => {
        if (upEvent.pointerId !== state.pointerId) return
        state.lastClientX = upEvent.clientX
        state.lastClientY = upEvent.clientY
        if (state.started) updateDragFrame(state)
        finish(false)
      }

      const onPointerCancel = (cancelEvent: PointerEvent) => {
        if (cancelEvent.pointerId !== state.pointerId) return
        finish(true)
      }

      const onKeyDown = (keyEvent: KeyboardEvent) => {
        if (keyEvent.key === 'Escape' && state.started) {
          keyEvent.preventDefault()
          keyEvent.stopPropagation()
          finish(true)
        }
      }

      document.addEventListener('pointermove', onPointerMove, { passive: false })
      document.addEventListener('pointerup', onPointerUp)
      document.addEventListener('pointercancel', onPointerCancel)
      document.addEventListener('keydown', onKeyDown, true)

      if (immediate) {
        event.preventDefault()
        activate()
      }
    },
    [
      announce,
      captureRects,
      cleanupDragVisuals,
      commitReorder,
      disabled,
      grabbedTask,
      translateTask,
      ui,
      updateDragFrame,
    ],
  )

  /** 键盘抓取与放下切换（通过 button 原生 click 触发，兼容屏幕阅读器浏览模式）。 */
  const handleToggleKeyboardGrab = useCallback(
    (task: string) => {
      if (disabled) return
      if (pointerUsedOnHandleRef.current) {
        pointerUsedOnHandleRef.current = false
        return
      }
      if (grabbedTask === task) {
        const finalOrder = keyboardOrder ?? tasks
        const initialOrder = grabInitialRef.current ?? tasks
        const finalIndex = finalOrder.indexOf(task)
        const changed = finalOrder.some((item, idx) => item !== initialOrder[idx])
        setGrabbedTask(null)
        setKeyboardOrder(null)
        grabInitialRef.current = null
        if (changed && finalIndex >= 0) {
          commitReorder(finalOrder, task, finalIndex, { task, action: 'handle' }, null)
        }
      } else {
        const rank = tasks.indexOf(task)
        grabInitialRef.current = [...tasks]
        setKeyboardOrder([...tasks])
        setGrabbedTask(task)
        if (rank >= 0) {
          announce(
            ui('priority.announcedGrab', {
              name: translateTask(task),
              rank: rank + 1,
              total: tasks.length,
            }),
            80,
          )
        }
      }
    },
    [announce, commitReorder, disabled, grabbedTask, keyboardOrder, tasks, translateTask, ui],
  )

  const handleKeyboardStep = useCallback(
    (event: React.KeyboardEvent<HTMLButtonElement>, task: string) => {
      if (grabbedTask !== task || disabled) return
      const currentOrder = keyboardOrder ?? tasks
      const index = currentOrder.indexOf(task)
      if (index < 0) return

      if (event.key === 'Escape') {
        event.preventDefault()
        event.stopPropagation()
        const initial = grabInitialRef.current ?? tasks
        const initialRank = initial.indexOf(task)
        const rects = captureRects()
        pendingFlipRef.current = rects
        pendingFocusRef.current = { task, action: 'handle' }
        setGrabbedTask(null)
        setKeyboardOrder(null)
        grabInitialRef.current = null
        announce(
          ui('priority.announcedCancelled', {
            name: translateTask(task),
            rank: (initialRank >= 0 ? initialRank : index) + 1,
          }),
        )
        return
      }

      let target = index
      if (event.key === 'ArrowUp') target = Math.max(0, index - 1)
      else if (event.key === 'ArrowDown') target = Math.min(currentOrder.length - 1, index + 1)
      else if (event.key === 'PageUp') target = Math.max(0, index - 10)
      else if (event.key === 'PageDown') target = Math.min(currentOrder.length - 1, index + 10)
      else if (event.key === 'Home') target = 0
      else if (event.key === 'End') target = currentOrder.length - 1
      else return

      event.preventDefault()
      if (target === index) return

      const rects = captureRects()
      const next = moveTask(currentOrder, index, target)
      suppressBlurCommitRef.current = true
      pendingFlipRef.current = rects
      pendingFocusRef.current = {
        task,
        action: 'handle',
        scrollEdge: !isFiltered
          ? (event.key === 'Home' ? 'top' : event.key === 'End' ? 'bottom' : undefined)
          : undefined,
      }
      setKeyboardOrder(next)
      announce(
        ui('priority.announcedMoved', {
          name: translateTask(task),
          rank: target + 1,
          total: next.length,
        }),
        320,
      )
    },
    [announce, captureRects, disabled, grabbedTask, isFiltered, keyboardOrder, tasks, translateTask, ui],
  )

  const handleGrabBlur = useCallback(
    (task: string) => {
      if (grabbedTask !== task || suppressBlurCommitRef.current) return
      const finalOrder = keyboardOrder ?? tasks
      const initialOrder = grabInitialRef.current ?? tasks
      const finalIndex = finalOrder.indexOf(task)
      const changed = finalOrder.some((item, idx) => item !== initialOrder[idx])
      setGrabbedTask(null)
      setKeyboardOrder(null)
      grabInitialRef.current = null
      if (changed && finalIndex >= 0) {
        commitReorder(finalOrder, task, finalIndex, undefined, null)
      }
    },
    [commitReorder, grabbedTask, keyboardOrder, tasks],
  )

  const commitRankInput = useCallback(
    (task: string, fromIndex: number, rawText: string) => {
      setEditingRankTask(null)
      if (disabled) return
      const parsed = Number.parseInt(rawText.trim(), 10)
      if (!Number.isFinite(parsed) || parsed < 1) return
      const targetIndex = Math.max(0, Math.min(activeTasks.length - 1, parsed - 1))
      if (targetIndex === fromIndex) return
      const rects = captureRects()
      const next = moveTask(activeTasks, fromIndex, targetIndex)
      const scrollEdge = !isFiltered
        ? (targetIndex === 0 ? 'top' : targetIndex === activeTasks.length - 1 ? 'bottom' : undefined)
        : undefined
      commitReorder(next, task, targetIndex, { task, action: 'handle', scrollEdge }, rects)
    },
    [activeTasks, captureRects, commitReorder, disabled, isFiltered],
  )

  const handleLocateTask = useCallback(
    (task: string) => {
      pendingFocusRef.current = { task, action: 'handle' }
      setSearch('')
      flashTask(task)
    },
    [flashTask],
  )

  if (textMode) {
    return (
      <div className="task-priority-editor is-text-mode">
        <div className="task-priority-toolbar">
          <span className="count-badge task-priority-count">
            {ui('priority.count', { total: tasks.length })}
          </span>
          <div className="task-priority-toolbar-actions">
            <button
              type="button"
              className="button secondary task-priority-tool-btn"
              disabled={disabled || isDefaultOrder}
              onClick={handleResetDefault}
            >
              <RotateCcw size={14} aria-hidden="true" />
              <span>{ui('priority.resetDefault')}</span>
            </button>
            <button
              type="button"
              className="button secondary task-priority-tool-btn"
              onClick={() => setTextMode(false)}
            >
              <ListOrdered size={14} aria-hidden="true" />
              <span>{ui('priority.visualMode')}</span>
            </button>
          </div>
        </div>
        <AutoTextarea
          id={id}
          value={value}
          disabled={disabled}
          label={label}
          invalid={invalid}
          onChange={onChange}
        />
      </div>
    )
  }

  const totalCount = activeTasks.length

  return (
    <div
      id={id}
      className="task-priority-editor"
      role="group"
      aria-label={label}
      aria-invalid={invalid || undefined}
      aria-describedby={invalid ? `${id}-status` : undefined}
    >
      <p role="status" aria-live="polite" aria-atomic="true" className="visually-hidden">
        {announcement}
      </p>

      <div className="task-priority-toolbar">
        <div className="task-priority-search input-icon">
          <Search size={14} aria-hidden="true" />
          <input
            id={`${id}-search`}
            type="text"
            aria-label={ui('priority.search')}
            placeholder={ui('priority.searchPlaceholder')}
            value={search}
            onChange={event => setSearch(event.target.value)}
          />
          {isFiltered && (
            <button
              type="button"
              className="task-priority-search-clear"
              aria-label={ui('priority.clearSearch')}
              title={ui('priority.clearSearch')}
              onClick={() => setSearch('')}
            >
              <X size={13} aria-hidden="true" />
            </button>
          )}
        </div>

        <span className="count-badge task-priority-count">
          {isFiltered
            ? ui('priority.filteredCount', { matched: visibleTasks.length, total: totalCount })
            : ui('priority.count', { total: totalCount })}
        </span>

        <div className="task-priority-toolbar-actions">
          <button
            type="button"
            className="button secondary task-priority-tool-btn icon-only"
            aria-label={ui('priority.scrollTop')}
            title={ui('priority.scrollTop')}
            onClick={() => listRef.current?.scrollTo({
              top: 0,
              behavior: prefersReducedMotion() ? 'auto' : 'smooth',
            })}
          >
            <ChevronsUp size={15} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="button secondary task-priority-tool-btn icon-only"
            aria-label={ui('priority.scrollBottom')}
            title={ui('priority.scrollBottom')}
            onClick={() => {
              const el = listRef.current
              if (el) {
                el.scrollTo({
                  top: el.scrollHeight,
                  behavior: prefersReducedMotion() ? 'auto' : 'smooth',
                })
              }
            }}
          >
            <ChevronsDown size={15} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="button secondary task-priority-tool-btn"
            disabled={disabled || isDefaultOrder}
            onClick={handleResetDefault}
          >
            <RotateCcw size={14} aria-hidden="true" />
            <span>{ui('priority.resetDefault')}</span>
          </button>
          <button
            type="button"
            className="button secondary task-priority-tool-btn"
            onClick={() => setTextMode(true)}
          >
            <Code2 size={14} aria-hidden="true" />
            <span>{ui('priority.textMode')}</span>
          </button>
        </div>

        {draggingTask !== null && (
          <div className="task-priority-drop-dock" aria-hidden="true">
            <div
              ref={topDropRef}
              data-quick-drop="top"
              className={`task-priority-drop-zone ${quickDropHover === 'top' ? 'is-active' : ''}`}
            >
              <ArrowUpToLine size={15} aria-hidden="true" />
              <span>{ui('priority.dropToTop')}</span>
            </div>
            <div
              ref={bottomDropRef}
              data-quick-drop="bottom"
              className={`task-priority-drop-zone ${quickDropHover === 'bottom' ? 'is-active' : ''}`}
            >
              <ArrowDownToLine size={15} aria-hidden="true" />
              <span>{ui('priority.dropToBottom', { total: totalCount })}</span>
            </div>
          </div>
        )}
      </div>

      {visibleTasks.length === 0 ? (
        <div className="task-priority-empty">{ui('priority.noMatch')}</div>
      ) : (
        <ol
          ref={listRef}
          role="list"
          className="task-priority-list"
          onFocus={event => {
            const target = event.target as HTMLElement | null
            if (!target?.matches?.(':focus-visible')) return
            const item = target.closest<HTMLElement>('.task-priority-item')
            if (!item || (item.getAnimations?.().length ?? 0) > 0) return
            item.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
          }}
        >
          {visibleTasks.map(task => {
            const globalIndex = rankByTask.get(task) ?? 0
            const rank = globalIndex + 1
            const taskLabel = translateTask(task)
            const categoryLabel = categories[task]
            const isGrabbed = grabbedTask === task
            const isDragging = draggingTask === task
            const isHighlighted = highlightedTask === task
            const isEditingRank = editingRankTask === task

            return (
              <li
                key={task}
                data-task={task}
                data-grabbed={isGrabbed || undefined}
                className={`task-priority-item${isDragging ? ' is-dragging' : ''}${isGrabbed ? ' is-grabbed' : ''}${isHighlighted ? ' is-highlighted' : ''}`}
                onPointerDown={event => {
                  if (event.pointerType !== 'mouse') return
                  const target = event.target as Element | null
                  if (target?.closest('button, input, a, textarea, select')) return
                  beginPointerSession(event, task, false)
                }}
              >
                <button
                  type="button"
                  className="task-priority-handle"
                  disabled={disabled}
                  aria-pressed={isGrabbed}
                  aria-label={ui('priority.dragHandle', { name: taskLabel, rank })}
                  onPointerDown={event => {
                    if (event.button === 0 && !disabled) {
                      pointerUsedOnHandleRef.current = true
                      event.stopPropagation()
                      beginPointerSession(event, task, true)
                    }
                  }}
                  onClick={() => handleToggleKeyboardGrab(task)}
                  onKeyDown={event => handleKeyboardStep(event, task)}
                  onBlur={() => handleGrabBlur(task)}
                >
                  <GripVertical size={16} aria-hidden="true" />
                </button>

                <input
                  type="text"
                  inputMode="numeric"
                  className="task-priority-rank-input"
                  disabled={disabled}
                  aria-label={ui('priority.rankInput', { name: taskLabel })}
                  value={isEditingRank ? rankDraft : String(rank)}
                  onFocus={event => {
                    setEditingRankTask(task)
                    setRankDraft(String(rank))
                    event.currentTarget.select()
                  }}
                  onChange={event => setRankDraft(event.target.value.replace(/[^\d]/g, ''))}
                  onBlur={() => {
                    if (editingRankTask === task) commitRankInput(task, globalIndex, rankDraft)
                  }}
                  onKeyDown={event => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      commitRankInput(task, globalIndex, rankDraft)
                    } else if (event.key === 'Escape') {
                      event.preventDefault()
                      setEditingRankTask(null)
                      event.currentTarget.blur()
                    }
                  }}
                />

                <div className="task-priority-body">
                  <span className="task-priority-name">{taskLabel}</span>
                  {categoryLabel && (
                    <span className="task-priority-category">{categoryLabel}</span>
                  )}
                  <span className="task-priority-key-hint" aria-hidden="true">
                    {isGrabbed ? ui('priority.keyHintGrabbed') : ui('priority.keyHintIdle')}
                  </span>
                </div>

                <div className="task-priority-actions">
                  {isFiltered && (
                    <button
                      type="button"
                      className="task-priority-move-btn"
                      aria-label={ui('priority.locateInList', { name: taskLabel })}
                      title={ui('priority.locateInList', { name: taskLabel })}
                      onClick={() => handleLocateTask(task)}
                    >
                      <LocateFixed size={14} aria-hidden="true" />
                    </button>
                  )}
                  <button
                    type="button"
                    data-move-action="top"
                    className="task-priority-move-btn"
                    disabled={disabled || globalIndex === 0}
                    aria-label={ui('priority.moveTop', { name: taskLabel })}
                    title={ui('priority.moveTop', { name: taskLabel })}
                    onClick={() => handleMoveButton(task, globalIndex, 0, 'top')}
                  >
                    <ArrowUpToLine size={14} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    data-move-action="up"
                    className="task-priority-move-btn"
                    disabled={disabled || globalIndex === 0}
                    aria-label={ui('priority.moveUp', { name: taskLabel })}
                    title={ui('priority.moveUp', { name: taskLabel })}
                    onClick={() => handleMoveButton(task, globalIndex, globalIndex - 1, 'up')}
                  >
                    <ArrowUp size={14} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    data-move-action="down"
                    className="task-priority-move-btn"
                    disabled={disabled || globalIndex === totalCount - 1}
                    aria-label={ui('priority.moveDown', { name: taskLabel })}
                    title={ui('priority.moveDown', { name: taskLabel })}
                    onClick={() => handleMoveButton(task, globalIndex, globalIndex + 1, 'down')}
                  >
                    <ArrowDown size={14} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    data-move-action="bottom"
                    className="task-priority-move-btn"
                    disabled={disabled || globalIndex === totalCount - 1}
                    aria-label={ui('priority.moveBottom', { name: taskLabel })}
                    title={ui('priority.moveBottom', { name: taskLabel })}
                    onClick={() => handleMoveButton(task, globalIndex, totalCount - 1, 'bottom')}
                  >
                    <ArrowDownToLine size={14} aria-hidden="true" />
                  </button>
                </div>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
