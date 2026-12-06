// @vitest-environment jsdom
import {afterEach, describe, expect, it, vi} from 'vitest'
import {cleanup, fireEvent, render, screen} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {translateUi} from '../i18n'
import type {DockCard} from '../api/types'
import type {CatalogShip} from '../mind/types'
import {candidateSearchText, compatibleCandidate, FleetCandidatePicker, moveCandidate} from './FleetCandidatePicker'

const settings = vi.hoisted(() => ({language: 'zh-CN' as Parameters<typeof translateUi>[0]}))
vi.mock('../app/context', () => ({useApp: () => ({language: settings.language, ui: (key: Parameters<typeof translateUi>[1], params: Record<string, string | number>) => translateUi(settings.language, key, params)})}))
afterEach(() => {cleanup(); localStorage.clear(); settings.language = 'zh-CN'})
const ship = (id: number, name: string, overrides = {}) => ({id, name, level: 80, group_type: 30221, rarity: 'SSR', base_rarity: 'SSR', review: false, affinity: 50, ...overrides}) as DockCard
const catalog: CatalogShip[] = [
  {name: '能代', type: '轻巡', nationality: 3, nation: '重樱', rarity: 'SSR', base_rarity: 'SSR', group_type: 30221, base_name: '能代', group: '', names: {en: 'Noshiro'}},
  {name: '贝尔法斯特', type: '轻巡', nationality: 2, nation: '皇家', rarity: 'SSR', base_rarity: 'SSR', group_type: 20212, base_name: '贝尔法斯特', group: '', names: {en: 'Belfast'}},
]
function picker(ships = [ship(1, '能代'), ship(2, '贝尔法斯特')]) {
  const apply = vi.fn()
  render(<MemoryRouter><FleetCandidatePicker instance="test" slot={4} ships={ships} catalog={catalog} assigned={new Set()} value={[]} disabled={false} onApply={apply} onClose={vi.fn()}/></MemoryRouter>)
  return apply
}
describe('指定替补队列', () => {
  it('matches Chinese names, initials and aliases and limits front/back candidates', () => {
    const search = candidateSearchText(ship(2, '贝尔法斯特'), catalog[1])
    expect(search).toContain('贝尔法斯特'); expect(search).toContain('befst'); expect(search).toContain('belfast')
    expect(compatibleCandidate(catalog[0], 4)).toBe(true)
    expect(compatibleCandidate(catalog[0], 1)).toBe(false)
    expect(compatibleCandidate(undefined, 4)).toBe(false)
  })
  it('reorders compact references and retains the old string format', () => {
    const queue = ['能代', {id: 2, name: '贝尔法斯特'}]
    expect(moveCandidate(queue, 0, 1)).toEqual([queue[1], queue[0]])
    expect(moveCandidate(queue, 0, -1)).toBe(queue)
  })
  it('searches and applies selected cards in explicit queue order', () => {
    const apply = picker()
    fireEvent.click(screen.getByRole('button', {name: '能代 #1'}))
    fireEvent.click(screen.getByRole('button', {name: '贝尔法斯特 #2'}))
    fireEvent.click(screen.getByRole('button', {name: '上移 贝尔法斯特'}))
    fireEvent.change(screen.getByRole('searchbox'), {target: {value: 'nd'}})
    expect(screen.getByRole('button', {name: '能代 #1'})).toBeTruthy()
    expect(screen.queryByRole('button', {name: '贝尔法斯特 #2'})).toBeNull()
    fireEvent.click(screen.getByRole('button', {name: '应用队列'}))
    expect(apply).toHaveBeenCalledWith([{id: 2, name: '贝尔法斯特'}, {id: 1, name: '能代'}])
  })
  it('disables duplicate copies and unconfirmed identities', () => {
    picker([ship(1, '能代'), ship(3, '能代'), ship(2, '贝尔法斯特', {review: true})])
    for (const name of ['能代 #1', '能代 #3', '贝尔法斯特 #2']) expect(screen.getByRole<HTMLButtonElement>('button', {name}).disabled).toBe(true)
  })
  it('offers the independent scanner when the ledger is empty', () => {
    picker([])
    expect(screen.getByRole('link', {name: '前往舰船扫描'}).getAttribute('href')).toBe('/i/test/task/DockScan')
    expect(screen.queryByRole('button', {name: '应用队列'})).toBeNull()
  })
  it('uses localized names in both cards and queue while retaining canonical identities', () => {
    settings.language = 'en-US'
    const apply = picker()
    const card = screen.getByRole('button', {name: 'Noshiro #1'})
    expect(card.querySelector('.fleet-member-art-footer .fleet-member-level')?.textContent).toBe('Lv.80')
    expect(card.querySelector('.fleet-member-position')).toBeNull()
    fireEvent.click(card)
    expect(document.querySelector('.fleet-candidate-queue li > span')?.textContent).toBe('Noshiro')
    fireEvent.click(screen.getByRole('button', {name: translateUi('en-US', 'rotation.confirmCandidates')}))
    expect(apply).toHaveBeenCalledWith([{id: 1, name: '能代'}])
  })

  it('restores filters after remount and isolates instances', () => {
    picker()
    fireEvent.change(screen.getByLabelText('等级范围 最低'), {target: {value: '81'}})
    fireEvent.change(screen.getByLabelText('稀有度'), {target: {value: 'SSR'}})
    fireEvent.change(screen.getByLabelText('排序依据'), {target: {value: 'level-asc'}})
    cleanup()
    picker()
    expect((screen.getByLabelText('等级范围 最低') as HTMLInputElement).value).toBe('81')
    expect((screen.getByLabelText('稀有度') as HTMLSelectElement).value).toBe('SSR')
    expect((screen.getByLabelText('排序依据') as HTMLSelectElement).value).toBe('level-asc')
    cleanup()
    render(<MemoryRouter><FleetCandidatePicker instance="other" slot={4} ships={[ship(1, '能代')]} catalog={catalog} assigned={new Set()} value={[]} disabled={false} onApply={vi.fn()} onClose={vi.fn()}/></MemoryRouter>)
    expect((screen.getByLabelText('等级范围 最低') as HTMLInputElement).value).toBe('')
  })

  it('filters by level/affinity ranges, rarity, breakthrough, sorting and batch actions', () => {
    const ships = [
      ship(1, '能代', {level: 75, affinity: 60, rarity: 'SSR', full_star: false}),
      ship(2, '贝尔法斯特', {level: 105, affinity: 100, rarity: 'SSR', full_star: true}),
      ship(3, '拉菲', {level: 118, affinity: 85, rarity: 'SR', full_star: true}),
    ]
    const extraCatalog: CatalogShip[] = [
      ...catalog,
      {name: '拉菲', type: '驱逐', nationality: 1, nation: '白鹰', rarity: 'SR', base_rarity: 'R', group_type: 10117, base_name: '拉菲', group: '改造', names: {en: 'Laffey'}},
    ]
    const apply = vi.fn()
    render(<MemoryRouter><FleetCandidatePicker instance="test" slot={4} ships={ships} catalog={extraCatalog} assigned={new Set()} value={[]} disabled={false} onApply={apply} onClose={vi.fn()}/></MemoryRouter>)

    fireEvent.change(screen.getByLabelText('等级范围 最低'), {target: {value: '100'}})
    expect(screen.queryByRole('button', {name: '能代 #1'})).toBeNull()
    expect(screen.getByRole('button', {name: '贝尔法斯特 #2'})).toBeTruthy()
    expect(screen.getByRole('button', {name: '拉菲 #3'})).toBeTruthy()

    fireEvent.change(screen.getByLabelText('排序依据'), {target: {value: 'level-asc'}})
    fireEvent.change(screen.getByLabelText('好感范围 最高'), {target: {value: '90'}})
    expect(screen.queryByRole('button', {name: '贝尔法斯特 #2'})).toBeNull()
    expect(screen.getByRole('button', {name: '拉菲 #3'})).toBeTruthy()

    fireEvent.click(screen.getByRole('button', {name: '重置筛选'}))
    fireEvent.change(screen.getByLabelText('稀有度'), {target: {value: 'SSR'}})
    fireEvent.change(screen.getByLabelText('突破状态'), {target: {value: 'yes'}})
    expect(screen.getByRole('button', {name: '贝尔法斯特 #2'})).toBeTruthy()
    expect(screen.queryByRole('button', {name: '能代 #1'})).toBeNull()

    fireEvent.click(screen.getByRole('button', {name: '重置筛选'}))
    fireEvent.change(screen.getByLabelText('排序依据'), {target: {value: 'level-asc'}})
    fireEvent.click(screen.getByRole('button', {name: '全选当前筛选'}))
    fireEvent.click(screen.getByRole('button', {name: '应用队列'}))
    expect(apply).toHaveBeenCalledWith([{id: 1, name: '能代'}, {id: 2, name: '贝尔法斯特'}, {id: 3, name: '拉菲'}])
  })
})
