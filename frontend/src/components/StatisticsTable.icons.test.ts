// @vitest-environment jsdom
import {describe, expect, it} from 'vitest'
import {resolveIcon} from './StatisticsTable'
import {gameArtwork, gameArtworkFallback} from '../lib/game-artwork'

describe('remote equipment and bundled interface icons', () => {
  it('resolves equipment IDs through the remote artwork catalog', () => {
    expect(new URL(gameArtwork('ships/20212.webp')).origin).toBe('https://image.nanoda.work')
    expect(gameArtworkFallback(gameArtwork('equipment/500.png'))).toBe('https://image.azurpilot.com/azurlane/equipment/500.png')
    expect(gameArtworkFallback('https://example.test/unrelated.png')).toBeUndefined()
    expect(resolveIcon('equipment:500')).toEqual({src: gameArtwork('equipment/500.png'), label: ''})
    expect(resolveIcon('equipment:unknown')).toBeUndefined()
  })

  it('retains local resource and recognition-template URLs', () => {
    expect(resolveIcon('石油')?.src).not.toMatch(/^https?:/)
    expect(resolveIcon('storage:templates/example')).toEqual({src: `${import.meta.env.BASE_URL}storage-items/templates/example.png`, label: ''})
  })

  it('uses complete inventory artwork with the matching recognition crop as fallback', () => {
    expect(resolveIcon('storage:templates/TEMPLATE_PROTOTYPE_GEAR_PARTS_T5')).toEqual({
      src: gameArtwork('items/props/17991.webp'), label: '',
      fallbackSrc: `${import.meta.env.BASE_URL}storage-items/templates/TEMPLATE_PROTOTYPE_GEAR_PARTS_T5.png`,
    })
  })

  it('resolves supplemental item icons through the same artwork service', () => {
    expect(resolveIcon('storage:templates/TEMPLATE_WEEKLY_FREE_SUPPLIES_PACK')?.src).toBe(gameArtwork('items/chargeicon/box3.png'))
    expect(resolveIcon('storage:templates/TEMPLATE_META_CRYSTAL_GANGUT_META')?.src).toBe(gameArtwork('items/props/21057.png'))
  })
})
