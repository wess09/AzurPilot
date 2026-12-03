import { describe, expect, it } from 'vitest'
import type { Schema } from '../api/types'
import {
  formatTaskPriority,
  getSchedulerTasks,
  getTaskCategoryMap,
  mergeTaskPriorityList,
  moveTask,
  parseTaskPriority,
  slotToTargetIndex,
} from './taskPriority'

describe('taskPriority 纯函数工具', () => {
  it('解析多行、全角分隔符、注释并按首次出现去重', () => {
    const raw = `
      # 高优先级任务
      Restart ＞ Commission > Tactical
      > Commission # 重复项应忽略
      Research ﹥ Exercise
    `
    expect(parseTaskPriority(raw)).toEqual([
      'Restart',
      'Commission',
      'Tactical',
      'Research',
      'Exercise',
    ])
    expect(parseTaskPriority('')).toEqual([])
    expect(parseTaskPriority(null)).toEqual([])
  })

  it('按标准分隔符格式化任务列表', () => {
    expect(formatTaskPriority(['Restart', 'Commission', 'Main'])).toBe(
      'Restart\n> Commission\n> Main',
    )
  })

  it('提取可调度任务、按默认邻位补齐新任务并过滤废弃任务', () => {
    const args = {
      General: {
        YukikazeTaskManager: {
          TaskPriorityAdjustment: {
            type: 'task_priority',
            value: 'Restart\n> Commission\n> Tactical\n> LegacyRemoved\n> Main',
          },
        },
      },
      Restart: { Scheduler: { Command: { type: 'input', value: 'Restart' } } },
      Commission: { Scheduler: { Command: { type: 'input', value: 'Commission' } } },
      Tactical: { Scheduler: { Command: { type: 'input', value: 'Tactical' } } },
      Main: { Scheduler: { Command: { type: 'input', value: 'Main' } } },
      NewExtraTask: { Scheduler: { Command: { type: 'input', value: 'NewExtraTask' } } },
    } satisfies Schema['args']
    const menu: Schema['menu'] = {
      Alas: { menu: 'collapse', page: 'setting', tasks: ['Alas', 'General', 'Restart'] },
      Reward: { menu: 'collapse', page: 'setting', tasks: ['Commission', 'Tactical'] },
      Farm: { menu: 'collapse', page: 'setting', tasks: ['Main', 'NewExtraTask'] },
      Tool: { menu: 'collapse', page: 'tool', tasks: ['Benchmark'] },
    }

    const schedulerTasks = getSchedulerTasks(args)
    expect(schedulerTasks).toEqual(['Restart', 'Commission', 'Tactical', 'Main', 'NewExtraTask'])

    // 用户将 Main 提到最前、遗漏了 Tactical 与 NewExtraTask，且含已废弃 LegacyRemoved
    const merged = mergeTaskPriorityList(
      'Main > Restart > LegacyRemoved > Commission',
      args.General.YukikazeTaskManager.TaskPriorityAdjustment.value,
      schedulerTasks,
    )
    // Tactical 在默认顺序中紧随 Commission 之后，NewExtraTask 追加在末尾，LegacyRemoved 被剔除
    expect(merged).toEqual(['Main', 'Restart', 'Commission', 'Tactical', 'NewExtraTask'])

    const labels: Record<string, string> = {
      'Menu.Alas.name': '系统',
      'Menu.Reward.name': '自动收获',
      'Menu.Farm.name': '出击',
      'Menu.Tool.name': '工具',
    }
    const categoryMap = getTaskCategoryMap(menu, key => labels[key] ?? key)
    expect(categoryMap.Restart).toBe('系统')
    expect(categoryMap.Commission).toBe('自动收获')
    expect(categoryMap.Benchmark).toBeUndefined()
  })

  it('准确计算拖拽槽位目标下标与首尾跨距移动', () => {
    expect(slotToTargetIndex(0, 0, 5)).toBe(0)
    expect(slotToTargetIndex(0, 1, 5)).toBe(0)
    expect(slotToTargetIndex(0, 2, 5)).toBe(1)
    expect(slotToTargetIndex(0, 5, 5)).toBe(4)
    expect(slotToTargetIndex(4, 0, 5)).toBe(0)
    expect(slotToTargetIndex(4, 4, 5)).toBe(4)
    expect(slotToTargetIndex(4, 5, 5)).toBe(4)

    const base = ['Restart', 'Commission', 'Research', 'Main', 'OperationHandover']
    // 从最后一个移到第一个
    expect(moveTask(base, 4, 0)).toEqual([
      'OperationHandover',
      'Restart',
      'Commission',
      'Research',
      'Main',
    ])
    // 从第一个移到最后一个
    expect(moveTask(base, 0, 4)).toEqual([
      'Commission',
      'Research',
      'Main',
      'OperationHandover',
      'Restart',
    ])
  })
})
