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
