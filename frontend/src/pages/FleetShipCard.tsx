import type {ReactNode} from 'react'
import {Pencil} from 'lucide-react'
import type {DockCard} from '../api/types'
import {useApp} from '../app/context'
import type {CatalogShip} from '../mind/types'
import {ledgerTypeIds} from '../fleet-tech/filters'
import {shipCardArtwork, unknownShipPortrait} from '../fleet-tech/ship-card-art'
import {Button} from '../components/ui/button'
import {RemoteImage} from '../components/RemoteImage'
import {useVisibleImage} from '../components/use-visible-image'

// Primary: portrait and name; secondary: level/type/faction; tertiary: copy ID and review state.
// Editing uses the shared modal; cards retain their height. Spacing and surfaces use existing theme tokens.
export function FleetShipCard({ship, name = ship.name, info, typeName, nationName, className, batch, disabled, onEdit, onDetails}: {
  ship: Omit<DockCard, 'level'> & {level: number | ''}; name?: string; info?: CatalogShip; typeName: string; nationName: string
  className: string; batch: ReactNode; disabled: boolean; onEdit: () => void; onDetails?: () => void
}) {
  const {ui, language} = useApp()
  const {ref, visible} = useVisibleImage()
  const artwork = shipCardArtwork(ship.group_type, ship.form === 'retrofit', ship.rarity, info?.nationality, ledgerTypeIds[info?.type ?? ''], language)
  const needsReview = ship.review || !ship.group_type
  return <article ref={ref} id={`ledger-ship-${ship.id}`} className={`ledger-ship-card ${className}`} aria-label={`${name || ui('analysis.new')} #${ship.id}`}>
    <div className="ledger-card-art">
      <img className="ledger-card-background" src={visible ? artwork.background : undefined} alt="" aria-hidden="true" draggable={false}/>
      <img className="ledger-card-nation" src={visible ? artwork.nationality : undefined} alt="" aria-hidden="true" draggable={false}/>
      {visible ? <RemoteImage draggable={false} className="ledger-card-portrait" frameClassName="remote-image-cover" src={artwork.portrait} fallbackSrc={unknownShipPortrait} alt={name} decoding="async" width={184} height={256}/> : <span className="ledger-card-image-placeholder remote-image-cover"/>}
      <div className="ledger-card-topline">{artwork.rarity ? <img draggable={false} className="ledger-card-rarity" src={visible ? artwork.rarity : undefined} alt={artwork.rarityLabel} title={artwork.rarityLabel}/> : <span>{ship.rarity || '—'}</span>}{batch}</div>
      <div className="ledger-card-art-footer"><span className="ledger-card-level"><small>Lv.</small>{ship.level || '—'}</span>{artwork.retrofit && <img className={`ledger-card-form${language === 'en-US' ? ' ledger-card-form-en' : ''}`} src={visible ? artwork.retrofit : undefined} alt={ui('analysis.retrofit')} title={ui('analysis.retrofit')} draggable={false} width={language === 'en-US' ? 76 : 32} height={language === 'en-US' ? 24 : 32}/>}</div>
    </div>
    <div className="ledger-card-body">
      <img className="ledger-card-watermark" src={visible ? artwork.nationality : undefined} alt="" aria-hidden="true" draggable={false}/>
      <h3 title={name}>{name || ui('analysis.new')}</h3>
      <div className="ledger-card-identity">{artwork.type && <img draggable={false} src={visible ? artwork.type : undefined} alt="" aria-hidden="true" width={26} height={16}/>}<span>{typeName}</span><span>{nationName}</span></div>
      <div className="ledger-card-record"><small>{info?.code != null ? `No.${String(info.code).padStart(3, '0')} · ` : ''}#{ship.id}</small><span className={needsReview ? 'ledger-card-review' : 'muted'}>{ui(needsReview ? 'analysis.needsReview' : ship.level ? 'analysis.normal' : 'analysis.missing')}</span></div>
      <p className="ledger-card-star">{ui('analysis.breakthrough')}: {ui(ship.full_star == null ? 'analysis.unknownValue' : ship.full_star ? 'analysis.fullStarYes' : 'analysis.fullStarNo')}</p>
    </div>
    <div className="ledger-card-actions">
      <Button type="button" variant="ghost" className="ledger-card-edit-button" disabled={disabled} aria-haspopup="dialog" onClick={onEdit}>{!onDetails && <Pencil size={14} aria-hidden="true"/>}{ui('analysis.editCard')}</Button>
      {onDetails && <Button type="button" variant="ghost" className="ledger-card-edit-button" aria-haspopup="dialog" onClick={onDetails}>{ui('analysis.shipDetails')}</Button>}
    </div>
  </article>
}
