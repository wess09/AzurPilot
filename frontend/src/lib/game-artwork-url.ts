/** Shared artwork hosts; interface icons and fallback portraits remain bundled. */
const domestic = 'https://image.nanoda.work/azurlane'
const international = 'https://image.azurpilot.com/azurlane'
const base = (import.meta.env.VITE_GAME_ARTWORK_BASE_URL || domestic).replace(/\/+$/, '')

export const gameArtwork = (path: string) => `${base}/${path}`

/** Both hosts share object paths; prefer the domestic host unless explicitly configured otherwise. */
export function gameArtworkFallback(src: string): string | undefined {
  const fallback = base === domestic ? international : domestic
  return src.startsWith(`${base}/`) ? `${fallback}/${src.slice(base.length + 1)}` : undefined
}
