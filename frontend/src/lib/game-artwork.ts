/** Game artwork is remote; interface icons and fallbacks stay bundled. */
import equipment from './equipment-art.json'
import storage from './storage-art.json'
import {gameArtwork} from './game-artwork-url'
export {gameArtwork, gameArtworkFallback} from './game-artwork-url'

const equipmentIcons: Record<string, string> = equipment
const storageIcons: Record<string, string> = storage

/** Different equipment IDs can share the same canonical image. */
export function equipmentArtwork(id: string | number): string | undefined {
  const image = equipmentIcons[String(id)]
  return image ? gameArtwork(`equipment/${image}`) : undefined
}

/** Artwork follows the existing merged warehouse template identity. */
export function storageArtwork(template: string) {
  const artwork = storageIcons[template]
  return artwork ? gameArtwork(artwork) : undefined
}
