import { describe, expect, it } from 'vitest'
import argsJson from '../../../module/config/argument/args.json'
import menuJson from '../../../module/config/argument/menu.json'
import zhCNJson from '../../../module/config/i18n/zh-CN.json'
import zhTWJson from '../../../module/config/i18n/zh-TW.json'
import enUSJson from '../../../module/config/i18n/en-US.json'
import jaJPJson from '../../../module/config/i18n/ja-JP.json'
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

  it('对齐后端 args.json 可调度任务合并规则并验证四语种任务名完整', () => {
    const args = argsJson as unknown as Schema['args']
    const menu = menuJson as unknown as Schema['menu']
    const defaultValue = args.General.YukikazeTaskManager.TaskPriorityAdjustment.value
    const schedulerTasks = getSchedulerTasks(args)

    expect(schedulerTasks.length).toBeGreaterThanOrEqual(75)
    expect(schedulerTasks).not.toContain('General')
    expect(schedulerTasks).not.toContain('Alas')

    const merged = mergeTaskPriorityList('OperationHandover > Restart', defaultValue, schedulerTasks)
    expect(merged[0]).toBe('OperationHandover')
    expect(merged[1]).toBe('Restart')
    expect(merged.length).toBe(schedulerTasks.length)
    expect(new Set(merged).size).toBe(schedulerTasks.length)
    expect(merged).not.toContain('Sos')
    expect(merged).not.toContain('HospitalEvent')

    type LocaleFile = {
      Menu: Record<string, { name: string }>
      Task: Record<string, { name: string }>
    }
    const locales: LocaleFile[] = [
      zhCNJson as unknown as LocaleFile,
      zhTWJson as unknown as LocaleFile,
      enUSJson as unknown as LocaleFile,
      jaJPJson as unknown as LocaleFile,
    ]

    for (const translations of locales) {
      for (const task of merged) {
        expect(typeof translations.Task[task]?.name).toBe('string')
        expect(translations.Task[task]!.name.length).toBeGreaterThan(0)
      }
      const categoryMap = getTaskCategoryMap(menu, key => {
        const [, group] = key.split('.')
        return translations.Menu[group!]?.name ?? key
      })
      expect(categoryMap.Commission).toBe(translations.Menu.Reward.name)
      expect(categoryMap.Restart).toBe(translations.Menu.Alas.name)
    }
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
