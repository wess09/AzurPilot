import type {DockDetails} from '../api/types'
import {useApp} from '../app/context'
import {Modal} from '../components/ui'
import {localeForLanguage, type UiKey} from '../i18n'

const metrics = {affinity: 'analysis.affinity', oil: 'analysis.oil', power: 'analysis.power'} as const
export const statLabels = {
  durability: 'analysis.durability', cannon: 'analysis.cannon', torpedo: 'analysis.torpedo', air: 'analysis.air',
  reload: 'analysis.reload', antiaircraft: 'analysis.antiaircraft', dodge: 'analysis.dodge', antisub: 'analysis.antisub',
} as const satisfies Record<keyof NonNullable<DockDetails['base_stats']>, UiKey>

export function hasShipDetails(ship: DockDetails) {
  return ship.affinity != null || ship.oil != null || ship.power != null
    || (ship.stars != null && ship.max_stars != null)
    || !!ship.skills?.length || !!(ship.base_stats && Object.keys(ship.base_stats).length)
}

export function skillLevelLabel(level: number | null) {
  return level == null ? '—' : level === 10 ? 'Lv.Max' : `Lv.${level}`
}

// The ship name anchors the dialog; short labels and aligned numbers carry the values.
// Use the existing modal, spacing scale and muted text token for the reading time.
export function FleetShipDetails({ship, onClose}: {ship: DockDetails & {name: string}; onClose: () => void}) {
  const {ui, language} = useApp()
  const facts: {label: UiKey; value: number | string}[] = Object.entries(metrics).flatMap(([field, label]) => {
    const value = ship[field as keyof typeof metrics]
    return value == null ? [] : [{label, value}]
  })
  if (ship.stars != null && ship.max_stars != null) {
    facts.unshift({label: 'analysis.stars', value: `${ship.stars} / ${ship.max_stars}`})
  }
  const stats = Object.entries(statLabels).flatMap(([field, label]) => {
    const value = ship.base_stats?.[field as keyof typeof statLabels]
    return value == null ? [] : [{label, value}]
  })
  const number = new Intl.NumberFormat(localeForLanguage(language))
  const timestamp = ship.detail_updated_at ? new Date(ship.detail_updated_at) : undefined
  const cells = (items: typeof facts, className = 'ledger-detail-numbers') => <dl className={className}>{items.map(({label, value}) =>
    <div key={label}><dt>{ui(label)}</dt><dd>{typeof value === 'number' ? number.format(value) : value}</dd></div>)}</dl>

  return <Modal className="ledger-detail-modal" title={`${ui('analysis.shipDetails')} · ${ship.name}`} onClose={onClose}>
    {!!facts.length && cells(facts, 'ledger-detail-numbers ledger-detail-metrics')}
    {!!stats.length && <section><h3>{ui('analysis.baseStats')}</h3>{cells(stats)}</section>}
    {!!ship.skills?.length && <section><h3>{ui('analysis.skillLevels')}</h3>
      <ol className="ledger-detail-skills">{ship.skills.map((level, index) =>
        <li key={index} title={level == null ? ui('analysis.needsReview') : undefined}>{skillLevelLabel(level)}</li>)}</ol>
    </section>}
    {timestamp && !Number.isNaN(timestamp.getTime()) && <p className="ledger-detail-time">{ui('analysis.detailTime')} <time dateTime={ship.detail_updated_at ?? undefined}>
      {new Intl.DateTimeFormat(localeForLanguage(language), {dateStyle: 'medium', timeStyle: 'short'}).format(timestamp)}</time></p>}
  </Modal>
}
