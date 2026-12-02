import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {expect, it} from 'vitest'
import {shipCardArtwork} from '../src/fleet-tech/ship-card-art.ts'

it('bundles distinct retrofit artwork for every rarity and both language families', () => {
  const hashes = new Set()
  for (const language of ['zh-CN', 'en-US']) {
    for (const tier of ['N', 'R', 'SR', 'SSR', 'UR', 'PR', 'DR']) {
      const src = shipCardArtwork(10117, true, tier, 1, 1, language).retrofit
      expect(src).toBe(`${import.meta.env.BASE_URL}ship-cards/retrofit/${language === 'en-US' ? 'en/' : ''}${tier.toLowerCase()}-retrofit.webp`)
      const bytes = readFileSync(new URL(`../public/${src.slice(import.meta.env.BASE_URL.length)}`, import.meta.url))
      hashes.add(createHash('sha256').update(bytes).digest('hex'))
      expect(shipCardArtwork(10117, false, tier, 1, 1, language).retrofit).toBeUndefined()
    }
  }
  expect(hashes.size).toBe(14)
})
