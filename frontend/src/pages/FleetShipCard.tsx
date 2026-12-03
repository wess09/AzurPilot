import type {ReactNode} from 'react'
import {Pencil} from 'lucide-react'
import type {DockCard} from '../api/types'
import {useApp} from '../app/context'
import type {CatalogShip} from '../mind/types'
import {ledgerTypeIds} from '../fleet-tech/filters'
import {affinityArtwork, shipCardArtwork, unknownShipPortrait, type ServerRegion} from '../fleet-tech/ship-card-art'
import {Button} from '../components/ui/button'
import {RemoteImage} from '../components/RemoteImage'
import {useVisibleImage} from '../components/use-visible-image'

function StarIcon({state}: {state: 'lit' | 'dim'}) {
  return <svg className={`ledger-star-icon ledger-star-${state}`} viewBox="0 0 24 24" width={15} height={15} aria-hidden="true">
    <path d="M12 2.2l2.92 5.92 6.53.95-4.72 4.6 1.11 6.5L12 17.1l-5.84 3.07 1.11-6.5-4.72-4.6 6.53-.95z" strokeLinejoin="round"/>
  </svg>
}

function inferredMaxStars(rarity: string, nationality?: number) {
  if (nationality === 98) return rarity === 'UR' ? 6 : rarity === 'SSR' ? 5 : 4
  if (rarity === 'UR' || rarity === 'SSR' || rarity === 'DR' || rarity === 'PR') return 6
  if (rarity === 'SR' || rarity === 'R') return 5
  if (rarity === 'N') return 4
  return undefined
}

// Primary: portrait and name; secondary: level/type/faction; tertiary: copy ID and review state.
// Editing uses the shared modal; cards retain their height. Spacing and surfaces use existing theme tokens.
export function FleetShipCard({ship, name = ship.name, info, typeName, nationName, region, className, batch, disabled, onEdit, onDetails}: {
  ship: Omit<DockCard, 'level'> & {level: number | ''}; name?: string; info?: CatalogShip; typeName: string; nationName: string; region?: ServerRegion | null
  className: string; batch: ReactNode; disabled: boolean; onEdit: () => void; onDetails?: () => void
}) {
  const {ui, language} = useApp()
  const {ref, visible} = useVisibleImage()
  const artwork = shipCardArtwork(ship.group_type, ship.form === 'retrofit', ship.rarity, info?.nationality, ledgerTypeIds[info?.type ?? ''], language)
  const affinity = affinityArtwork(ship.affinity, info?.nationality, region, language)
  const needsReview = ship.review || !ship.group_type
  const hasStarCount = ship.stars != null && ship.max_stars != null && ship.max_stars > 0
  const fallbackMax = !hasStarCount && ship.full_star === true ? inferredMaxStars(ship.base_rarity || info?.base_rarity || ship.rarity, info?.nationality) : undefined
  const displayMax = hasStarCount ? ship.max_stars! : fallbackMax
  const displayStars = hasStarCount ? Math.max(0, Math.min(ship.stars!, ship.max_stars!)) : fallbackMax
  const starStateText = ui(ship.full_star == null ? 'analysis.unknownValue' : ship.full_star ? 'analysis.fullStarYes' : 'analysis.fullStarNo')
  const starLabel = hasStarCount
    ? `${ui('analysis.stars')} ${ship.stars}/${ship.max_stars} · ${ui('analysis.breakthrough')}: ${starStateText}`
    : `${ui('analysis.breakthrough')}: ${starStateText}`
  return <article ref={ref} id={`ledger-ship-${ship.id}`} className={`ledger-ship-card ${className}`} aria-label={`${name || ui('analysis.new')} #${ship.id}`}>
    <div className="ledger-card-art">
      <img className="ledger-card-background" src={visible ? artwork.background : undefined} alt="" aria-hidden="true" draggable={false}/>
      <img className="ledger-card-nation" src={visible ? artwork.nationality : undefined} alt="" aria-hidden="true" draggable={false}/>
      {visible ? <RemoteImage draggable={false} className="ledger-card-portrait" frameClassName="remote-image-cover" src={artwork.portrait} fallbackSrc={unknownShipPortrait} alt={name} decoding="async" width={184} height={256}/> : <span className="ledger-card-image-placeholder remote-image-cover"/>}
      <div className="ledger-card-topline">{artwork.rarity ? <img draggable={false} className="ledger-card-rarity" src={visible ? artwork.rarity : undefined} alt={artwork.rarityLabel} title={artwork.rarityLabel}/> : <span>{ship.rarity || '—'}</span>}<div className="ledger-card-topright">{affinity && <span className="ledger-card-affinity" title={`${ui('analysis.affinity')}: ${affinity.value} (${affinity.label})`}><img draggable={false} className="ledger-card-affinity-icon" src={visible ? affinity.src : undefined} alt={`${ui('analysis.affinity')} ${affinity.label} ${affinity.value}`} width={36} height={36}/><span className="ledger-card-affinity-value">{affinity.value}</span></span>}{batch}</div></div>
      <div className="ledger-card-art-footer"><span className="ledger-card-level"><small>Lv.</small>{ship.level || '—'}</span>{artwork.retrofit && <img className={`ledger-card-form${language === 'en-US' ? ' ledger-card-form-en' : ''}`} src={visible ? artwork.retrofit : undefined} alt={ui('analysis.retrofit')} title={ui('analysis.retrofit')} draggable={false} width={language === 'en-US' ? 76 : 32} height={language === 'en-US' ? 24 : 32}/>}</div>
    </div>
    <div className="ledger-card-body">
      <img className="ledger-card-watermark" src={visible ? artwork.nationality : undefined} alt="" aria-hidden="true" draggable={false}/>
      <h3 title={name}>{name || ui('analysis.new')}</h3>
      <div className="ledger-card-identity">{artwork.type && <img draggable={false} src={visible ? artwork.type : undefined} alt="" aria-hidden="true" width={26} height={16}/>}<span>{typeName}</span><span>{nationName}</span></div>
      <div className="ledger-card-record"><small>{info?.code != null ? `No.${String(info.code).padStart(3, '0')} · ` : ''}#{ship.id}</small><span className={needsReview ? 'ledger-card-review' : 'muted'}>{ui(needsReview ? 'analysis.needsReview' : ship.level ? 'analysis.normal' : 'analysis.missing')}</span></div>
      <div className="ledger-card-star" aria-label={starLabel} title={starLabel}>
        {displayMax != null && displayStars != null ? <>
          <span className="ledger-card-stars" aria-hidden="true">
            {Array.from({length: displayMax}, (_, index) => <StarIcon key={index} state={index < displayStars ? 'lit' : 'dim'}/>)}
          </span>
          <span className={`ledger-card-star-count${ship.full_star ? ' is-full' : ''}`}>{hasStarCount ? `${ship.stars}/${ship.max_stars}` : starStateText}</span>
        </> : <span>{ui('analysis.breakthrough')}: {starStateText}</span>}
      </div>
    </div>
    <div className="ledger-card-actions">
      <Button type="button" variant="ghost" className="ledger-card-edit-button" disabled={disabled} aria-haspopup="dialog" onClick={onEdit}>{!onDetails && <Pencil size={14} aria-hidden="true"/>}{ui('analysis.editCard')}</Button>
      {onDetails && <Button type="button" variant="ghost" className="ledger-card-edit-button" aria-haspopup="dialog" onClick={onDetails}>{ui('analysis.shipDetails')}</Button>}
    </div>
  </article>
}
