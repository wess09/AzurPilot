// @vitest-environment jsdom
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { AppContext, type AppContextValue } from '../app/context'
import type { Schema } from '../api/types'
import { translateUi, type Language } from '../i18n'
import { FieldInput } from './FieldInput'

beforeAll(() => {
  if (typeof globalThis.ResizeObserver === 'undefined') {
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver
  }
})

afterEach(cleanup)

const sampleSchema: Schema = {
  menu: {
    Alas: { menu: 'collapse', page: 'setting', tasks: ['Restart'] },
    Reward: { menu: 'collapse', page: 'setting', tasks: ['Commission', 'Research', 'OperationHandover'] },
    Farm: { menu: 'collapse', page: 'setting', tasks: ['Main'] },
  },
  args: {
    General: {
      YukikazeTaskManager: {
        TaskPriorityAdjustment: {
          type: 'task_priority',
          value: 'Restart\n> Commission\n> Research\n> Main\n> OperationHandover',
        },
      },
    },
    Restart: { Scheduler: { Command: { type: 'input', value: 'Restart' } } },
    Commission: { Scheduler: { Command: { type: 'input', value: 'Commission' } } },
    Research: { Scheduler: { Command: { type: 'input', value: 'Research' } } },
    Main: { Scheduler: { Command: { type: 'input', value: 'Main' } } },
    OperationHandover: { Scheduler: { Command: { type: 'input', value: 'OperationHandover' } } },
  },
  translations: {},
}

const taskLabelsByLang: Record<Exclude<Language, 'zh-CN-neko'>, Record<string, string>> = {
  'zh-CN': {
    'Menu.Alas.name': '系统',
    'Menu.Reward.name': '自动收获',
    'Menu.Farm.name': '出击',
    'Task.Restart.name': '重启设置',
    'Task.Commission.name': '委托',
    'Task.Research.name': '科研项目',
    'Task.Main.name': '主线图-1',
    'Task.OperationHandover.name': '作战交接',
  },
  'zh-TW': {
    'Menu.Alas.name': '系統',
    'Menu.Reward.name': '自動收穫',
    'Menu.Farm.name': '出擊',
    'Task.Restart.name': '重啟設定',
    'Task.Commission.name': '委託',
    'Task.Research.name': '科研項目',
    'Task.Main.name': '主線圖-1',
    'Task.OperationHandover.name': '作戰交接',
  },
  'en-US': {
    'Menu.Alas.name': 'System',
    'Menu.Reward.name': 'Rewards',
    'Menu.Farm.name': 'Campaign',
    'Task.Restart.name': 'Restart',
    'Task.Commission.name': 'Commission',
    'Task.Research.name': 'Research',
    'Task.Main.name': 'Main Stage 1',
    'Task.OperationHandover.name': 'Operation Handover',
  },
  'ja-JP': {
    'Menu.Alas.name': 'システム',
    'Menu.Reward.name': '自動報酬',
    'Menu.Farm.name': '出撃',
    'Task.Restart.name': '再起動設定',
    'Task.Commission.name': '委託',
    'Task.Research.name': '科学研究',
    'Task.Main.name': 'メイン海域-1',
    'Task.OperationHandover.name': '作戦引き継ぎ',
  },
}

function Harness({
  language = 'zh-CN',
  initial = 'Restart\n> Commission\n> Research\n> Main\n> OperationHandover',
  onChangeSpy,
}: {
  language?: Language
  initial?: string
  onChangeSpy?: (value: string) => void
}) {
  const [value, setValue] = useState(initial)
  const dict = taskLabelsByLang[language === 'zh-CN-neko' ? 'zh-CN' : language]
  const ctx = {
    schema: sampleSchema,
    language,
    t: (key: string) => dict[key] ?? key,
    ui: (key, params) => translateUi(language, key, params),
  } as AppContextValue

  return (
    <AppContext.Provider value={ctx}>
      <FieldInput
        id="General.YukikazeTaskManager.TaskPriorityAdjustment"
        label="任务优先级调整"
        type="task_priority"
        value={value}
        defaultValue={sampleSchema.args.General!.YukikazeTaskManager!.TaskPriorityAdjustment!.value}
        onChange={next => {
          const text = String(next)
          setValue(text)
          onChangeSpy?.(text)
        }}
      />
    </AppContext.Provider>
  )
}

describe('TaskPriorityEditor 组件交互', () => {
  it('随当前界面语言显示专属本地化任务名称与分类', () => {
    const { rerender } = render(<Harness language="zh-CN" />)
    const zhItems = screen.getAllByRole('listitem')
    expect(zhItems.map(el => el.querySelector('.task-priority-name')?.textContent)).toEqual([
      '重启设置',
      '委托',
      '科研项目',
      '主线图-1',
      '作战交接',
    ])
    expect(zhItems[1]?.querySelector('.task-priority-category')?.textContent).toBe('自动收获')

    rerender(<Harness language="en-US" />)
    expect(screen.getAllByRole('listitem').map(el => el.querySelector('.task-priority-name')?.textContent)).toEqual([
      'Restart',
      'Commission',
      'Research',
      'Main Stage 1',
      'Operation Handover',
    ])

    rerender(<Harness language="ja-JP" />)
    expect(screen.getAllByRole('listitem')[0]?.querySelector('.task-priority-name')?.textContent).toBe('再起動設定')

    rerender(<Harness language="zh-TW" />)
    expect(screen.getAllByRole('listitem')[4]?.querySelector('.task-priority-name')?.textContent).toBe('作戰交接')
  })

  it('支持将最后一项一键置顶、输入序号跳转、恢复默认与切换文本模式', () => {
    const spy = vi.fn()
    render(<Harness onChangeSpy={spy} />)

    // 从最后一个（作战交接）一键置顶到第 1 位
    fireEvent.click(screen.getByRole('button', { name: '作战交接 置顶' }))
    expect(spy).toHaveBeenLastCalledWith(
      'OperationHandover\n> Restart\n> Commission\n> Research\n> Main',
    )
    expect(screen.getAllByRole('listitem')[0]?.dataset.task).toBe('OperationHandover')

    // 输入序号将最后一项（主线图-1，第 5 位）跳到第 2 位
    const mainRank = screen.getByRole('textbox', { name: '主线图-1 优先级序号' })
    fireEvent.focus(mainRank)
    fireEvent.change(mainRank, { target: { value: '2' } })
    fireEvent.keyDown(mainRank, { key: 'Enter' })
    expect(spy).toHaveBeenLastCalledWith(
      'OperationHandover\n> Main\n> Restart\n> Commission\n> Research',
    )

    // 恢复默认顺序
    fireEvent.click(screen.getByRole('button', { name: '恢复默认' }))
    expect(spy).toHaveBeenLastCalledWith(
      'Restart\n> Commission\n> Research\n> Main\n> OperationHandover',
    )

    // 切换文本模式编辑后返回块状视图
    fireEvent.click(screen.getByRole('button', { name: '文本模式' }))
    const textarea = screen.getByRole('textbox', { name: '任务优先级调整' })
    fireEvent.focus(textarea)
    fireEvent.change(textarea, { target: { value: 'Commission > Restart > Research > Main > OperationHandover' } })
    fireEvent.blur(textarea)
    fireEvent.click(screen.getByRole('button', { name: '块状拖动' }))
    expect(screen.getAllByRole('listitem')[0]?.dataset.task).toBe('Commission')
  })

  it('支持键盘抓取后按 Home 直接从末尾移到首位及按 Esc 取消', () => {
    const spy = vi.fn()
    render(<Harness onChangeSpy={spy} />)

    const lastHandle = screen.getByRole('button', { name: '拖动排序 作战交接（第 5 位）' })
    fireEvent.click(lastHandle)
    expect(lastHandle.getAttribute('aria-pressed')).toBe('true')

    // Home 移到第 1 位，再按 Esc 取消，不应触发提交
    fireEvent.keyDown(lastHandle, { key: 'Home' })
    expect(screen.getAllByRole('listitem')[0]?.dataset.task).toBe('OperationHandover')
    fireEvent.keyDown(screen.getByRole('button', { name: '拖动排序 作战交接（第 1 位）' }), { key: 'Escape' })
    expect(spy).not.toHaveBeenCalled()
    expect(screen.getAllByRole('listitem')[4]?.dataset.task).toBe('OperationHandover')

    // 再次抓取、Home 到首位并点击确认放下
    const handleAgain = screen.getByRole('button', { name: '拖动排序 作战交接（第 5 位）' })
    fireEvent.click(handleAgain)
    fireEvent.keyDown(handleAgain, { key: 'Home' })
    fireEvent.click(screen.getByRole('button', { name: '拖动排序 作战交接（第 1 位）' }))
    expect(spy).toHaveBeenLastCalledWith(
      'OperationHandover\n> Restart\n> Commission\n> Research\n> Main',
    )
  })

  it('支持搜索过滤后直接置顶并保留在完整列表中的真实排名', () => {
    const spy = vi.fn()
    render(<Harness onChangeSpy={spy} />)

    const searchInput = screen.getByRole('textbox', { name: '搜索任务' })
    fireEvent.change(searchInput, { target: { value: '交接' } })

    const filteredItems = screen.getAllByRole('listitem')
    expect(filteredItems).toHaveLength(1)
    expect(within(filteredItems[0]!).getByDisplayValue('5')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '作战交接 置顶' }))
    expect(spy).toHaveBeenLastCalledWith(
      'OperationHandover\n> Restart\n> Commission\n> Research\n> Main',
    )
    expect(within(screen.getAllByRole('listitem')[0]!).getByDisplayValue('1')).toBeTruthy()
  })

  it('支持指针拖动至顶部快速置顶区，将最后一项直接移至第 1 位', () => {
    const spy = vi.fn()
    render(<Harness onChangeSpy={spy} />)

    const lastHandle = screen.getByRole('button', { name: '拖动排序 作战交接（第 5 位）' })
    fireEvent.pointerDown(lastHandle, { button: 0, pointerId: 1, clientX: 40, clientY: 220 })

    const topZone = document.querySelector<HTMLElement>('[data-quick-drop="top"]')
    expect(topZone).toBeTruthy()
    vi.spyOn(topZone!, 'getBoundingClientRect').mockReturnValue({
      x: 10,
      y: 10,
      left: 10,
      top: 10,
      right: 260,
      bottom: 46,
      width: 250,
      height: 36,
      toJSON: () => ({}),
    })

    fireEvent.pointerMove(document, { pointerId: 1, clientX: 80, clientY: 24 })
    expect(topZone!.classList.contains('is-active')).toBe(true)

    fireEvent.pointerUp(document, { pointerId: 1, clientX: 80, clientY: 24 })
    expect(spy).toHaveBeenLastCalledWith(
      'OperationHandover\n> Restart\n> Commission\n> Research\n> Main',
    )
    expect(screen.getAllByRole('listitem')[0]?.dataset.task).toBe('OperationHandover')
  })
})
