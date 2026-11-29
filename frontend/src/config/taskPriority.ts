/**
 * @fileoverview 任务优先级列表解析、默认邻位合并与重排纯函数工具（与后端 module/config/task_priority.py 对齐）。
 */

import type { Schema } from '../api/types'

export const PRIORITY_SEPARATOR = '\n> '

/**
 * 解析任务优先级配置文本，去除注释、标准化全角分隔符并按首次出现顺序去重。
 */
export function parseTaskPriority(value: unknown): string[] {
  if (value === null || value === undefined || value === '') return []
  const text = String(value).replace(/[＞﹥›˃ᐳ❯]/g, '>')
  const tasks: string[] = []
  const seen = new Set<string>()
  for (const rawLine of text.split(/\r?\n/)) {
    const line = (rawLine.split('#', 1)[0] ?? '').trim()
    if (!line) continue
    for (const rawTask of line.split('>')) {
      const task = rawTask.trim()
      if (!task || seen.has(task)) continue
      seen.add(task)
      tasks.push(task)
    }
  }
  return tasks
}

/**
 * 将有序任务标识列表格式化为后端配置使用的优先级字符串。
 */
export function formatTaskPriority(tasks: readonly string[]): string {
  return tasks
    .map(task => String(task).trim())
    .filter(Boolean)
    .join(PRIORITY_SEPARATOR)
}

/**
 * 从 schema.args 中提取实际参与原生调度的任务名列表（含 Scheduler.Command）。
 */
export function getSchedulerTasks(args?: Schema['args']): string[] {
  if (!args) return []
  const tasks: string[] = []
  const seen = new Set<string>()
  for (const groups of Object.values(args)) {
    const command = groups?.Scheduler?.Command?.value
    if (typeof command === 'string' && command && !seen.has(command)) {
      seen.add(command)
      tasks.push(command)
    }
  }
  return tasks
}

/**
 * 从菜单结构中构建「任务标识 -> 所属分类本地化名称」映射（排除工具页）。
 */
export function getTaskCategoryMap(
  menu?: Schema['menu'],
  translate?: (key: string) => string,
): Record<string, string> {
  if (!menu) return {}
  const categories: Record<string, string> = {}
  for (const [menuKey, group] of Object.entries(menu)) {
    if (group.page === 'tool') continue
    const label = translate ? translate(`Menu.${menuKey}.name`) : menuKey
    for (const task of group.tasks) {
      if (!(task in categories)) categories[task] = label
    }
  }
  return categories
}

function insertByDefaultNeighbors(
  ordered: string[],
  task: string,
  defaultOrder: readonly string[],
): void {
  if (ordered.includes(task)) return
  const defaultIndex = defaultOrder.indexOf(task)
  if (defaultIndex < 0) {
    ordered.push(task)
    return
  }

  let prevTask: string | undefined
  for (let i = defaultIndex - 1; i >= 0; i -= 1) {
    const candidate = defaultOrder[i]!
    if (ordered.includes(candidate)) {
      prevTask = candidate
      break
    }
  }

  let nextTask: string | undefined
  for (let i = defaultIndex + 1; i < defaultOrder.length; i += 1) {
    const candidate = defaultOrder[i]!
    if (ordered.includes(candidate)) {
      nextTask = candidate
      break
    }
  }

  if (prevTask !== undefined) {
    ordered.splice(ordered.indexOf(prevTask) + 1, 0, task)
  } else if (nextTask !== undefined) {
    ordered.splice(ordered.indexOf(nextTask), 0, task)
  } else {
    ordered.push(task)
  }
}

/**
 * 合并当前优先级文本与默认模板顺序，补齐新增可调度任务并过滤已废弃任务。
 */
export function mergeTaskPriorityList(
  current: unknown,
  defaultValue?: unknown,
  availableTasks?: readonly string[],
): string[] {
  const defaultOrder = parseTaskPriority(defaultValue)
  const currentParsed = parseTaskPriority(current)
  const available = availableTasks && availableTasks.length > 0
    ? [...availableTasks]
    : defaultOrder.length > 0
      ? [...defaultOrder, ...currentParsed.filter(task => !defaultOrder.includes(task))]
      : currentParsed

  if (available.length === 0) return []
  const availableSet = new Set(available)

  const ordered: string[] = []
  for (const task of currentParsed) {
    if (availableSet.has(task) && !ordered.includes(task)) ordered.push(task)
  }

  const defaultAvailable = defaultOrder.filter(task => availableSet.has(task))
  for (const task of defaultAvailable) {
    if (!ordered.includes(task)) insertByDefaultNeighbors(ordered, task, defaultAvailable)
  }
  for (const task of available) {
    if (!ordered.includes(task)) insertByDefaultNeighbors(ordered, task, defaultAvailable)
  }

  return ordered
}

/**
 * 将列表中间隙插入槽位（0..length）转换为移除源元素后的目标下标。
 * 若槽位就在原元素自身前后（无实际顺序变化），返回原下标 fromIndex。
 */
export function slotToTargetIndex(fromIndex: number, dropSlot: number, length: number): number {
  const clampedSlot = Math.max(0, Math.min(length, dropSlot))
  if (clampedSlot === fromIndex || clampedSlot === fromIndex + 1) return fromIndex
  return clampedSlot > fromIndex ? clampedSlot - 1 : clampedSlot
}

/**
 * 将 fromIndex 处的任务移动到 toIndex 位置，返回新数组；若位置未变则返回原数组的浅拷贝。
 */
export function moveTask(tasks: readonly string[], fromIndex: number, toIndex: number): string[] {
  if (tasks.length <= 1 || fromIndex < 0 || fromIndex >= tasks.length) return [...tasks]
  const target = Math.max(0, Math.min(tasks.length - 1, toIndex))
  if (fromIndex === target) return [...tasks]
  const next = [...tasks]
  const [moved] = next.splice(fromIndex, 1)
  if (moved !== undefined) next.splice(target, 0, moved)
  return next
}
