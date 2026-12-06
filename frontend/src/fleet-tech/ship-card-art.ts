/** Artwork references only; ship identity and attributes come from the existing catalog. */
import art from './ship-card-art.json'
import {gameArtwork} from '../lib/game-artwork-url'
import type {Language} from '../i18n'

const portraits: Record<string, {base: string; retrofit?: string}> = art.portraits
const nationalities: Record<string, string> = art.nationalities
const types: Record<string, string> = art.types
const backgrounds: Record<string, string> = {N: 'n', R: 'r', SR: 'sr', SSR: 'ssr', UR: 'ur', PR: 'ssr', DR: 'ur'}
const asset = (path: string) => `${import.meta.env.BASE_URL}ship-cards/${path}`

export const unknownShipPortrait = asset('unknown-ship.webp')

export type ServerRegion = 'cn' | 'en' | 'jp' | 'tw'

const affinityLabels: Record<ServerRegion, readonly [string, string, string, string, string, string]> = {
  cn: ['失望', '陌生', '友好', '喜欢', '爱', '誓约'],
  tw: ['失望', '陌生', '友好', '喜歡', '愛', '誓約'],
  jp: ['失望', '知り合い', '友好', '好き', '愛', 'ケッコン'],
  en: ['Disappoint', 'Stranger', 'Friendly', 'Crush', 'Love', 'Oath'],
}

function resolveRegion(region?: ServerRegion | null, language: Language = 'zh-CN'): ServerRegion {
  if (region) return region
  if (language === 'en-US') return 'en'
  if (language === 'ja-JP') return 'jp'
  if (language === 'zh-TW') return 'tw'
  return 'cn'
}

export function affinityArtwork(affinity: number | null | undefined, nationality?: number, region?: ServerRegion | null, language: Language = 'zh-CN') {
  if (affinity == null) return undefined
  const tier = (affinity <= 30 ? 1 : affinity <= 60 ? 2 : affinity <= 80 ? 3 : affinity <= 89 ? 4 : affinity <= 100 ? 5 : 6) as 1 | 2 | 3 | 4 | 5 | 6
  const variant = nationality === 97 ? '-meta' : nationality === 107 ? '-imas' : ''
  const server = resolveRegion(region, language)
  return {
    src: asset(`intimacy/${server}/intimacy-${tier}${variant}.webp`),
    label: affinityLabels[server][tier - 1]!,
    value: affinity,
  }
}

export function emotionArtwork(emotion: number | null | undefined) {
  if (emotion == null || !Number.isInteger(emotion) || emotion < 0 || emotion > 150) return undefined
  const tier = emotion >= 120 ? 'excited' : emotion >= 40 ? 'happy' : emotion > 0 ? 'neutral' : 'sad'
  return {
    src: asset(`emotion/${tier}.webp`),
    tier,
    value: emotion,
  }
}

export function shipCardArtwork(group: number | null | undefined, retrofit: boolean, rarity: string, nationality?: number, type?: number, language: Language = 'zh-CN') {
  const portrait = group == null ? undefined : portraits[String(group)]
  const english = language === 'en-US'
  const tier = backgrounds[rarity] == null ? 'n' : rarity.toLowerCase()
  return {
    portrait: portrait ? gameArtwork(`ships/${retrofit && portrait.retrofit ? portrait.retrofit : portrait.base}`) : unknownShipPortrait,
    retrofit: retrofit ? asset(`retrofit/${english ? 'en/' : ''}${tier}-retrofit.webp`) : undefined,
    background: asset(`rarity/${backgrounds[rarity] ?? 'n'}-background.webp`),
    rarity: backgrounds[rarity] == null ? undefined : asset(`rarity/${english ? '' : 'cn/'}${tier}-emblem.webp`),
    rarityLabel: english ? ({SR: 'E', SSR: 'SR', PR: 'PRY'}[rarity] ?? rarity) : rarity,
    nationality: asset(`nationality/${nationalities[String(nationality)] ?? (nationality != null && nationality >= 100 ? 'collaboration' : 'universal')}.webp`),
    type: type == null || !types[String(type)] ? undefined : asset(`type/${types[String(type)]}.webp`),
  }
}
