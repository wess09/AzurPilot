// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import { AppContext, type AppContextValue } from '../app/context'
import { translateUi } from '../i18n'
import { FleetInfo } from './FleetInfoPage'

function info(value: unknown) {
  return render(<AppContext.Provider value={{
    ui: (key, params) => translateUi('zh-CN', key, params),
  } as AppContextValue}><FleetInfo value={value}/></AppContext.Provider>)
}

afterEach(cleanup)

describe('舰队信息心情兼容性', () => {
  it.each([undefined, {}, '{}'])('无扫描记录时保留舰队和位置占位：%j', value => {
    const view = info(value)
    expect(view.container.querySelectorAll('.fleet-grid > *')).toHaveLength(8)
    const surface = screen.getByRole('region', {name: '水面舰队'})
    const submarine = screen.getByRole('region', {name: '潜艇舰队'})
    expect(within(surface).getAllByRole('heading', {name: /^第/})).toHaveLength(6)
    expect(within(submarine).getAllByRole('heading', {name: /^第/})).toHaveLength(2)
    expect(surface.querySelectorAll('.fleet-column')).toHaveLength(12)
    expect(submarine.querySelectorAll('.fleet-column')).toHaveLength(2)
    expect(view.container.querySelectorAll('.fleet-empty-slot')).toHaveLength(42)
    expect(screen.queryByText('还没有舰队扫描记录')).toBeNull()
    expect(view.container.querySelector('.fleet-column')?.textContent).toContain('舰位 4')
  })

  it('潜艇扫描结果只显示在独立的两支潜艇舰队中', () => {
    info({submarine: {1: [{name: '潜艇甲', slot: 1}], 2: ['潜艇乙'], 3: ['额外记录']}})
    const submarines = screen.getByRole('region', {name: '潜艇舰队'})
    expect(within(submarines).getByRole('article', {name: '舰位 1 · 潜艇甲'})).toBeTruthy()
    expect(within(submarines).getByText('潜艇乙')).toBeTruthy()
    expect(within(screen.getByRole('region', {name: '水面舰队'})).queryByText('潜艇乙')).toBeNull()
    expect(screen.queryByText('额外记录')).toBeNull()
  })

  it('显示名称等级和心情，零值有效，缺失或越界为未知', () => {
    info({vanguard: {1: [
      {name: '甲', level: 125, emotion: 150}, {name: '乙', level: 100, emotion: 0},
      {name: '丙', level: 70, emotion: null}, {name: '丁', level: 10, emotion: 151},
    ]}})
    expect(screen.getByText('甲')).toBeTruthy()
    expect(screen.getByText((_, node) => node?.className === 'fleet-member-level' && node.textContent === 'Lv.125')).toBeTruthy()
    expect(screen.getByLabelText('心情 150').querySelector('img')?.getAttribute('src')).toContain('emotion/excited.webp')
    expect(screen.getByText((_, node) => node?.className === 'fleet-member-level' && node.textContent === 'Lv.100')).toBeTruthy()
    expect(screen.getByLabelText('心情 0').querySelector('img')?.getAttribute('src')).toContain('emotion/sad.webp')
    expect(screen.getByText((_, node) => node?.className === 'fleet-member-level' && node.textContent === 'Lv.70')).toBeTruthy()
    expect(screen.getByText((_, node) => node?.className === 'fleet-member-level' && node.textContent === 'Lv.10')).toBeTruthy()
    expect(screen.getAllByLabelText('心情 未知')).toHaveLength(2)
    expect(screen.getAllByLabelText('心情 未知')[0]?.querySelector('img')).toBeNull()
  })

  it('兼容旧字符串舰船与旧对象、JSON 字符串', () => {
    info(JSON.stringify({main: {1: ['旧舰船', {name: '旧对象', level: 125}]}}))
    expect(screen.getByText('旧舰船')).toBeTruthy()
    expect(screen.getByText('旧对象')).toBeTruthy()
    expect(screen.getByText((_, node) => node?.className === 'fleet-member-level' && node.textContent === 'Lv.125')).toBeTruthy()
    expect(screen.getAllByLabelText('心情 未知')).toHaveLength(2)
  })

  it('显示实际舰位，旧记录不按数组位置推断舰位', () => {
    const view = info({vanguard: {1: [{name: '花月', slot: 5, level: 105}, {name: '旧对象'}]}})
    expect(screen.getByRole('article', {name: '舰位 5 · 花月'})).toBeTruthy()
    const column = view.container.querySelector('.fleet-column')!
    expect(column.textContent).not.toContain('舰位 4')
    expect(column.textContent).not.toContain('舰位 6')
  })
})
