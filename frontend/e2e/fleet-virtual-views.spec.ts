import {expect, test} from '@playwright/test'
import {resolve} from 'node:path'
import type {DockReport, LedgerDifference} from '../src/api/types'
import {rpc} from './fleet-helpers'
import {routeRpc} from './rpc-route'

test('large ship ledgers window cards and table rows while keeping search, deep links and drafts', async ({page}, info) => {
  const instance = `virtual-${info.testId.replace(/[^a-z0-9]/gi, '').slice(-12)}`
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.addInitScript(() => {
    if (location.protocol !== 'http:') return
    localStorage.setItem('azurpilot.theme', localStorage.getItem('azurpilot.theme') ?? 'modern-light')
    localStorage.setItem('azurpilot.material', 'plain')
    localStorage.setItem('azurpilot.language', 'zh-CN')
  })
  // Stable local bitmap responses keep this regression focused on viewport admission and DOM size.
  await page.route('**/azurlane/ships/*', route => route.fulfill({path: resolve('public/ship-cards/unknown-ship.webp'), contentType: 'image/webp'}))
  await page.goto('/')
  await rpc(page, 'instances.create', {name: instance})
  const catalog = await rpc(page, 'mind.catalog', {instance})
  const identities = [10706, 20212, 30184, 10117, 29901, 20109].map(group => catalog.ships.find(ship => ship.group_type === group && ship.group !== '改造')!)
  const before = await rpc(page, 'dock.report', {instance})
  const saved = await rpc(page, 'dock.patch', {instance, revision: before.revision, changes: Array.from({length: 2050}, (_, index) => {
    const ship = identities[index % identities.length]!
    return {name: ship.name, group_type: ship.group_type, rarity: ship.rarity, base_rarity: ship.base_rarity, level: index % 125 + 1, form: 'base', review: false}
  })})
  await page.goto('about:blank')
  await page.goto(`/#/i/${instance}/task/FleetAnalysis?tab=data`)
  const grid = page.locator('.ledger-card-virtual'), cards = page.locator('.ledger-ship-card')
  await expect(grid).toHaveAttribute('data-item-count', '2050')
  await expect.poll(() => cards.count()).toBeGreaterThan(0)
  expect(await cards.count()).toBeLessThan(60)
  await expect.poll(() => cards.locator('img[src*="/azurlane/ships/"]').count()).toBeGreaterThan(0)
  const pending = cards.filter({has: page.locator('.ledger-card-image-placeholder')})
  await expect.poll(() => pending.count()).toBeGreaterThan(0)
  await expect(pending.locator('img[src]')).toHaveCount(0)
  const first = await cards.first().getAttribute('id')
  await page.locator('#main-content').evaluate(element => {element.scrollTop = element.scrollHeight})
  await expect.poll(() => cards.first().getAttribute('id')).not.toBe(first)
  expect(await cards.count()).toBeLessThan(60)
  await expect.poll(() => cards.last().locator('.ledger-card-portrait').count()).toBe(1)
  await page.getByRole('heading', {name: '舰船数据', exact: true}).scrollIntoViewIfNeeded()
  const search = page.getByRole('searchbox')
  const identity = identities[0]!
  await search.fill(identity.name)
  await expect(page.locator('[data-item-count]').first()).toHaveAttribute('data-item-count', String(saved.ships.filter(ship => ship.name.includes(identity.name)).length))
  await search.fill('')
  await expect(grid).toHaveAttribute('data-item-count', '2050')
  await page.locator('.ledger-filters summary').click()
  await page.locator('#main-content').evaluate(element => {element.scrollTop = element.scrollHeight / 2})
  expect(await cards.count()).toBeLessThan(60)
  await page.getByRole('button', {name: '表格', exact: true}).click()
  const table = page.locator('.ledger-table-wrap table'), rows = table.locator('tbody tr[id^="ledger-ship-"]')
  await expect(table).toHaveAttribute('aria-rowcount', '2051')
  await expect.poll(() => rows.count()).toBeGreaterThan(0)
  expect(await rows.count()).toBeLessThan(60)
  const id = await rows.first().getAttribute('id')
  const field = table.locator(`#${id} input[type=number]`)
  const level = await field.inputValue(), changed = level === '124' ? '123' : '124'
  await field.fill(changed)
  const scroll = page.locator('.ledger-table-wrap [data-slot=table-container]')
  await scroll.evaluate(element => {element.scrollTop = element.scrollHeight})
  await expect.poll(() => rows.last().getAttribute('id')).not.toBe(id)
  expect(await rows.count()).toBeLessThan(60)
  await search.click()
  await scroll.evaluate(element => {element.scrollTop = 0})
  await expect(field).toHaveValue(changed)
  await page.getByRole('button', {name: '角色卡', exact: true}).click()
  const numericId = Number(id!.replace('ledger-ship-', ''))
  await page.goto(`/#/i/${instance}/task/FleetAnalysis?tab=data&ship=${numericId}`)
  const card = page.locator(`#${id}`)
  await expect(card).toBeVisible()
  await card.getByRole('button', {name: '编辑舰船', exact: true}).click()
  await expect(page.getByRole('dialog').getByRole('spinbutton')).toHaveValue(changed)
  await page.keyboard.press('Escape')
  await page.getByRole('button', {name: '放弃草稿', exact: true}).click()
  const far = saved.ships.filter(ship => ship.group_type === 29901).at(-1)!
  await page.goto(`/#/i/${instance}/task/FleetAnalysis?tab=data&ship=${far.id}`)
  const farCard = page.locator(`#ledger-ship-${far.id}`)
  await expect(farCard).toBeInViewport()
  await page.getByRole('button', {name: '表格', exact: true}).click()
  await expect(page.locator(`.ledger-table-wrap #ledger-ship-${far.id}`)).toBeInViewport()
  await page.getByRole('button', {name: '角色卡', exact: true}).click()
  await page.setViewportSize({width: 375, height: 844})
  await expect.poll(() => page.locator('.ledger-card-virtual-row').first().evaluate(element => getComputedStyle(element).gridTemplateColumns.split(' ').length)).toBe(2)
  await expect.poll(() => cards.count()).toBeLessThan(30)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await page.evaluate(() => {localStorage.setItem('azurpilot.theme', 'minimal')})
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'minimal')
  await expect(farCard).toBeInViewport()
  await expect.poll(() => cards.count()).toBeLessThan(30)
  expect(errors).toEqual([])
})

test('large scan differences mount only nearby cards and preserve target choices when scrolled away', async ({page}, info) => {
  const instance = `virtual-scan-${info.repeatEachIndex}-${info.retry}`
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  const pending: LedgerDifference[] = Array.from({length: 1924}, (_, index) => ({
    id: `ship:${index + 1}`, kind: 'ship', name: `舰船 ${index + 1}`, group_type: 10117,
    operation: index < 19 ? 'resolve' : 'remove', ship_id: index < 19 ? null : index + 1,
    before: index < 19 ? null : {name: `舰船 ${index + 1}`, level: 100},
    after: index < 19 ? {name: `舰船 ${index + 1}`, level: 125, skills: [10, 9, 10]} : null,
    fields: ['level'], candidates: index < 19 ? [{id: 4, name: '拉菲', level: 100}] : [],
  }))
  const report: DockReport = {instance, revision: 'saved', updated_at: null, min_level: 1, max_level: 125,
    ships: [], complete: false, review_count: 0, source: 'ledger', pending_revision: 'pending', pending_changes: pending}
  const applied: unknown[] = []
  await page.addInitScript(() => {
    if (location.protocol !== 'http:') return
    localStorage.setItem('azurpilot.language', 'zh-CN')
    localStorage.setItem('azurpilot.theme', 'modern-light')
    localStorage.setItem('azurpilot.material', 'plain')
  })
  await page.goto('/')
  await rpc(page, 'instances.create', {name: instance})
  await routeRpc(page, client => {
    const server = client.connectToServer()
    client.onMessage(message => {
      const request = JSON.parse(message)
      if (request.method === 'dock.applyPending') {
        applied.push(request.params)
        report.pending_changes = report.pending_changes.filter(item => item.operation === 'resolve')
        report.pending_revision = 'remaining'
      } else if (request.method !== 'dock.report') {server.send(message); return}
      client.send(JSON.stringify({v: 1, type: 'response', id: request.id, ok: true, result: report}))
    })
    server.onMessage(message => client.send(message))
  })
  await page.goto('about:blank')
  await page.goto(`/#/i/${instance}/task/FleetAnalysis?tab=scan`)

  const cards = page.locator('.ledger-difference')
  const region = page.getByRole('region', {name: '待确认差异', exact: true})
  const target = page.getByRole('combobox', {name: '目标卡片 ship:1', exact: true})
  const last = cards.filter({has: page.getByRole('heading', {name: /^舰船 1924 ·/})})
  const scroll = (end: boolean) => region.evaluate((viewport, bottom) => {
    viewport.scrollTop = bottom ? viewport.scrollHeight : 0
  }, end)
  await expect(target).toBeVisible()
  await expect(page.getByText('已确认舰船: 0 · 待确认差异: 1924')).toBeVisible()
  const dom = await page.evaluate(() => ({cards: document.querySelectorAll('.ledger-difference').length,
    elements: document.querySelectorAll('*').length}))
  await info.attach('scan-dom', {body: JSON.stringify(dom), contentType: 'application/json'})
  expect(dom.cards, `${dom.elements} elements in the document`).toBeLessThan(20)

  await region.scrollIntoViewIfNeeded()
  await target.click()
  await page.getByRole('option', {name: '拉菲 #4 · Lv.100', exact: true}).click()
  await expect(target).toHaveText('拉菲 #4 · Lv.100')
  await page.getByRole('button', {name: '全部拒绝', exact: true}).focus()
  await scroll(true)
  await expect(last).toBeInViewport()
  await expect(target).toHaveCount(0)
  expect(await cards.count()).toBeLessThan(20)
  await scroll(false)
  await expect(target).toHaveText('拉菲 #4 · Lv.100')
  await expect(page.getByRole('button', {name: '接受 ship:1', exact: true})).toBeEnabled()

  await page.setViewportSize({width: 375, height: 812})
  await region.scrollIntoViewIfNeeded()
  await scroll(true)
  await expect(last).toBeInViewport()
  expect(await cards.count()).toBeLessThan(20)

  const batch = page.getByRole('button', {name: '应用全部可确认差异 (1905)', exact: true})
  await batch.click()
  const dialog = page.getByRole('dialog', {name: '应用全部可确认差异'})
  await expect(dialog.getByText(/移除 1905/)).toBeVisible()
  await dialog.getByRole('button', {name: '取消', exact: true}).click()
  expect(applied).toEqual([])
  await batch.click()
  await dialog.getByRole('button', {name: '确认批量应用', exact: true}).click()
  await expect(page.getByText('已确认舰船: 0 · 待确认差异: 19')).toBeVisible()
  expect(applied).toEqual([{instance, revision: 'saved', pending_revision: 'pending'}])
  expect(errors).toEqual([])
})

test('technology and cultivation window large tables while deep links and totals use all records', async ({page}, info) => {
  const instance = `virtual-analysis-${info.repeatEachIndex}-${info.retry}`
  await page.addInitScript(() => {
    if (location.protocol === 'http:') localStorage.setItem('azurpilot.language', 'zh-CN')
  })
  await page.goto('/')
  await rpc(page, 'instances.create', {name: instance})
  const catalog = await rpc(page, 'fleetTech.catalog', {instance})
  const ships = catalog.ships.filter(ship => ship.technology)
  const unique = [...new Map(ships.map(ship => [ship.group_type, ship])).values()]
  const sample = unique.filter(ship => ['N', 'R', 'SR', 'SSR', 'UR'].includes(ship.rarity)).slice(0, 120)
  expect(sample).toHaveLength(120)
  const dock = await rpc(page, 'dock.report', {instance})
  const saved = await rpc(page, 'dock.patch', {instance, revision: dock.revision, changes: sample.map(ship => ({
    group_type: ship.group_type, name: ship.name, level: 110, rarity: ship.rarity, base_rarity: ship.rarity, extra_exp: 0,
  }))})
  const plan = await rpc(page, 'mind.plan', {instance, revision: saved.revision, ship_ids: saved.ships.map(ship => ship.id), target_level: 120})

  const base = `/#/i/${instance}/task/FleetAnalysis`
  const target = unique.reduce((last, ship) => ship.code > last.code ? ship : last)
  await page.goto('about:blank')
  await page.goto(`${base}?tab=technology&group=${target.group_type}`)
  const technology = page.getByRole('region', {name: '舰队科技', exact: true})
  await expect(technology.locator(`#technology-${target.group_type}`)).toBeInViewport()
  await expect.poll(async () => Number(await technology.locator('tbody').getAttribute('data-item-count'))).toBeGreaterThan(400)
  expect(await technology.locator('tbody tr[data-group]').count()).toBeLessThan(30)

  await page.getByRole('tab', {name: '养成计算', exact: true}).click()
  const cultivation = page.getByRole('region', {name: '养成计算', exact: true})
  await expect(cultivation.getByRole('table')).toHaveAttribute('aria-rowcount', '121')
  await expect(page.getByText(`计入 ${plan.included - plan.unknown} 种舰船`, {exact: false})).toBeVisible()
  expect(await cultivation.locator('tr[data-index]').count()).toBeLessThan(30)
  await cultivation.evaluate(element => {
    element.scrollIntoView({block: 'center'})
    element.scrollTop = element.scrollHeight
  })
  await expect(cultivation.locator('tr[aria-rowindex="121"]')).toBeInViewport()
  await page.getByRole('checkbox', {name: '全选当前筛选'}).uncheck()
  await expect(page.getByText(/计入 0 种舰船/)).toBeVisible()
})
