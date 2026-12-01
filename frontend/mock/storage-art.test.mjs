import {readFileSync} from 'node:fs'
import {expect, it} from 'vitest'

const readJson = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'))
const catalog = readJson('../../assets/stats/storage_items/catalog.json')
const ships = readJson('../../assets/ship/ship_names.json')
const artwork = readJson('../src/lib/storage-art.json')

it('resolves Valentine gifts by their donors, including gifts sharing item 44003', () => {
  const donors = new Map(Object.entries(ships.portrait_templates).map(([group, ship]) => [ship.default, group]))
  const gifts = catalog.items.filter(item => item.warehouse_template.startsWith('TEMPLATE_VALENTINE_GIFT_') && item.warehouse_template !== 'TEMPLATE_VALENTINE_GIFT_SELECTION_2018')
  expect(gifts).toHaveLength(758)
  for (const gift of gifts) {
    const group = donors.get(gift.warehouse_template.replace('TEMPLATE_VALENTINE_GIFT_', 'TEMPLATE_'))
    expect(group, gift.warehouse_template).toBeDefined()
    expect(artwork[gift.warehouse_template], gift.warehouse_template).toBe(`items/ships/${group}0.png`)
  }
})

it('has complete artwork for every merged inventory group', () => {
  expect(catalog.items.filter(item => !artwork[item.warehouse_template])).toEqual([])
  expect(Object.keys(artwork).sort()).toEqual(catalog.items.map(item => item.warehouse_template).sort())
})
