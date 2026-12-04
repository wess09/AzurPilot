/** Ordered reserves are references to confirmed dock cards, never copied ship profiles. */
import {useMemo, useState} from 'react'
import {Link} from 'react-router-dom'
import {pinyin} from 'pinyin-pro'
import {ArrowDown, ArrowUp, RotateCcw, X} from 'lucide-react'
import {useApp} from '../app/context'
import type {DockCard} from '../api/types'
import type {CatalogShip} from '../mind/types'
import {localeForLanguage} from '../i18n'
import {fleetRarities, ledgerShipTypes, ledgerTypeIds} from '../fleet-tech/filters'
import {fleetFactionOrder, translateFleetTech} from '../fleet-tech/i18n'
import {Modal} from '../components/ui'
import {Button} from '../components/ui/button'
import {Input} from '../components/ui/input'
import {RemoteImage} from '../components/RemoteImage'
import {shipCardArtwork, unknownShipPortrait} from '../fleet-tech/ship-card-art'
import {shipName} from '../fleet-tech/shipNames'
import {useFleetPreference} from '../fleet-tech/preferences'

export type RotationCandidate = string | {id?: number; name: string}
export type CandidateSort = 'level-desc' | 'level-asc' | 'affinity-desc' | 'affinity-asc' | 'rarity-desc' | 'code-asc'
export const candidateName = (item: RotationCandidate) => typeof item === 'string' ? item : item.name
const front = new Set(['驱逐', '轻巡', '重巡', '超巡', '导驱', '运输'])
const back = new Set(['战列', '战巡', '航战', '正航', '轻航', '维修', '重炮'])
const rarityRank = fleetRarities.slice(0, 5)
const parseBound = (value: string) => {
  const trimmed = value.trim()
  if (!trimmed) return undefined
  const parsed = Number(trimmed)
  return Number.isFinite(parsed) ? parsed : undefined
}
export function compatibleCandidate(info: CatalogShip | undefined, slot: number) {
  return !!info && (slot <= 3 ? back : front).has(info.type)
}
export function candidateSearchText(ship: DockCard, info?: CatalogShip) {
  const names = [ship.name, info?.raw_name, ...Object.values(ship.names ?? {}), ...Object.values(info?.names ?? {})].filter((name): name is string => !!name)
  return [...names, ...names.map(name => pinyin(name, {pattern: 'first', toneType: 'none', type: 'array'}).join('')), String(ship.id)].join(' ').toLocaleLowerCase()
}
export function moveCandidate(queue: RotationCandidate[], index: number, delta: number) {
  const destination = index + delta
  if (destination < 0 || destination >= queue.length) return queue
  const next = [...queue]; [next[index], next[destination]] = [next[destination]!, next[index]!]
  return next
}

export function FleetCandidatePicker({instance, slot, ships, catalog, assigned, value, disabled, onApply, onClose}: {
  instance: string; slot: number; ships: DockCard[]; catalog: CatalogShip[]; assigned: Set<string>
  value: RotationCandidate[]; disabled: boolean; onApply: (queue: RotationCandidate[]) => void; onClose: () => void
}) {
  const {ui, language} = useApp()
  const [queue, setQueue] = useState(value)
  const useFilter = <T extends string | boolean,>(name: string, fallback: T) => useFleetPreference<T>(instance, `rotation.${slot}.${name}`, fallback)
  const [query, setQuery] = useFilter<string>('query', '')
  const [type, setType] = useFilter<string>('type', ''), [nation, setNation] = useFilter<string>('nation', ''), [rarity, setRarity] = useFilter<string>('rarity', ''), [fullStar, setFullStar] = useFilter<'' | 'yes' | 'no'>('fullStar', '')
  const [minLevel, setMinLevel] = useFilter<string>('minLevel', ''), [maxLevel, setMaxLevel] = useFilter<string>('maxLevel', '')
  const [minAffinity, setMinAffinity] = useFilter<string>('minAffinity', ''), [maxAffinity, setMaxAffinity] = useFilter<string>('maxAffinity', '')
  const [lowLevel, setLowLevel] = useFilter<boolean>('lowLevel', false), [lowAffinity, setLowAffinity] = useFilter<boolean>('lowAffinity', false)
  const [freeOnly, setFreeOnly] = useFilter<boolean>('freeOnly', true), [availableOnly, setAvailableOnly] = useFilter<boolean>('availableOnly', false)
  const [sortBy, setSortBy] = useFilter<CandidateSort>('sortBy', 'level-desc')
  const tr = (key: string) => translateFleetTech(language, key)
  const typeLabel = (value: string) => value === '导驱' ? value : ledgerTypeIds[value] ? tr(`type.${ledgerTypeIds[value]}`) : value
  const nationLabel = (id: number, fallback: string) => {
    const key = `nation.${id}`, translated = tr(key)
    return translated === key ? fallback : translated
  }
  const infoByName = useMemo(() => new Map(catalog.map(info => [info.name, info])), [catalog])
  const shipByName = useMemo(() => new Map(ships.map(ship => [ship.name, ship])), [ships])
  const displayName = (name: string) => shipName({name, names: {...infoByName.get(name)?.names, ...shipByName.get(name)?.names}}, language)
  const names = new Set(queue.map(candidateName))
  const counts = useMemo(() => {
    const result = new Map<string, number>()
    for (const ship of ships) result.set(ship.name, (result.get(ship.name) ?? 0) + 1)
    return result
  }, [ships])
  const rows = useMemo(() => ships.map(ship => ({
    ship,
    info: infoByName.get(ship.name),
    search: candidateSearchText(ship, infoByName.get(ship.name)),
  })).filter(({info}) => compatibleCandidate(info, slot)), [ships, infoByName, slot])
  const typeOptions = useMemo(() => [...new Set(rows.map(({info}) => info!.type))]
    .sort((a, b) => ledgerShipTypes.indexOf(a) - ledgerShipTypes.indexOf(b)), [rows])
  const nationOptions = useMemo(() => {
    const map = new Map<number, string>()
    for (const {info} of rows) if (info?.nationality != null && !map.has(info.nationality)) map.set(info.nationality, info.nation ?? String(info.nationality))
    return [...map.entries()].sort(([a], [b]) => {
      const ia = fleetFactionOrder.indexOf(a), ib = fleetFactionOrder.indexOf(b)
      return (ia < 0 ? fleetFactionOrder.length : ia) - (ib < 0 ? fleetFactionOrder.length : ib) || a - b
    })
  }, [rows])
  const minLv = parseBound(minLevel), maxLv = parseBound(maxLevel)
  const minAff = parseBound(minAffinity), maxAff = parseBound(maxAffinity)
  const isUnavailable = (ship: DockCard) => ship.review || counts.get(ship.name) !== 1 || assigned.has(ship.name)
  const collator = useMemo(() => new Intl.Collator(localeForLanguage(language), {numeric: true}), [language])
  const visible = rows
    .filter(({ship, info, search}) => (!query || search.includes(query.trim().toLocaleLowerCase()))
      && (!type || info?.type === type) && (!nation || String(info?.nationality) === nation)
      && (!rarity || ship.rarity === rarity)
      && (!fullStar || (fullStar === 'yes' ? ship.full_star === true : ship.full_star === false))
      && (minLv === undefined || ship.level >= minLv) && (maxLv === undefined || ship.level <= maxLv)
      && (minAff === undefined || ship.affinity != null && ship.affinity >= minAff)
      && (maxAff === undefined || ship.affinity != null && ship.affinity <= maxAff)
      && (!lowLevel || ship.level < 120) && (!lowAffinity || ship.affinity != null && ship.affinity < 100)
      && (!freeOnly || !assigned.has(ship.name)) && (!availableOnly || !isUnavailable(ship)))
    .sort((a, b) => {
      let diff = 0
      switch (sortBy) {
        case 'level-desc': diff = b.ship.level - a.ship.level; break
        case 'level-asc': diff = a.ship.level - b.ship.level; break
        case 'affinity-desc': diff = (b.ship.affinity ?? -1) - (a.ship.affinity ?? -1); break
        case 'affinity-asc': diff = (a.ship.affinity ?? 999) - (b.ship.affinity ?? 999); break
        case 'rarity-desc': diff = rarityRank.indexOf(b.ship.rarity) - rarityRank.indexOf(a.ship.rarity) || b.ship.level - a.ship.level; break
        case 'code-asc': diff = (a.info?.code ?? 999999) - (b.info?.code ?? 999999); break
      }
      return diff || collator.compare(displayName(a.ship.name), displayName(b.ship.name)) || a.ship.id - b.ship.id
    })
  const addable = visible.filter(({ship}) => !isUnavailable(ship) && !names.has(ship.name))
  const eligibleCount = visible.filter(({ship}) => !isUnavailable(ship)).length
  const hasCustomFilters = !!(query || type || nation || rarity || fullStar || minLevel || maxLevel || minAffinity || maxAffinity || lowLevel || lowAffinity || !freeOnly || availableOnly || sortBy !== 'level-desc')
  function resetFilters() {
    setQuery(''); setType(''); setNation(''); setRarity(''); setFullStar('')
    setMinLevel(''); setMaxLevel(''); setMinAffinity(''); setMaxAffinity('')
    setLowLevel(false); setLowAffinity(false); setFreeOnly(true); setAvailableOnly(false); setSortBy('level-desc')
  }
  function addAllVisible() {
    if (!addable.length) return
    setQueue(current => {
      const seen = new Set(current.map(candidateName))
      const next = [...current]
      for (const {ship} of addable) {
        if (next.length >= 100) break
        if (!seen.has(ship.name)) {seen.add(ship.name); next.push({id: ship.id, name: ship.name})}
      }
      return next
    })
  }
  function toggle(ship: DockCard) {
    setQueue(current => names.has(ship.name) ? current.filter(item => candidateName(item) !== ship.name)
      : current.length < 100 ? [...current, {id: ship.id, name: ship.name}] : current)
  }
  return <Modal className="fleet-candidate-dialog" title={`${ui('rotation.configureCandidates')} · ${ui('fleet.slot', {number: slot})}`} onClose={onClose}>
    {!ships.length ? <div className="fleet-candidate-empty"><p>{ui('rotation.candidateEmpty')}</p><Link to={`/i/${encodeURIComponent(instance)}/task/DockScan`} onClick={onClose}>{ui('rotation.scanDock')}</Link></div> : <>
    <div className="fleet-candidate-search-row">
      <Input type="search" aria-label={ui('rotation.candidateSearch')} placeholder={ui('rotation.candidateSearch')} value={query} onChange={event => setQuery(event.target.value)}/>
      <select aria-label={ui('analysis.sort')} value={sortBy} onChange={event => setSortBy(event.target.value as CandidateSort)}>
        <option value="level-desc">{ui('rotation.sortLevelDesc')}</option>
        <option value="level-asc">{ui('rotation.sortLevelAsc')}</option>
        <option value="affinity-desc">{ui('rotation.sortAffinityDesc')}</option>
        <option value="affinity-asc">{ui('rotation.sortAffinityAsc')}</option>
        <option value="rarity-desc">{ui('rotation.sortRarityDesc')}</option>
        <option value="code-asc">{ui('rotation.sortCodeAsc')}</option>
      </select>
      {hasCustomFilters && <Button type="button" size="sm" variant="outline" onClick={resetFilters}><RotateCcw size={13}/>{ui('rotation.resetFilters')}</Button>}
    </div>
    <div className="fleet-candidate-filters">
      <select aria-label={ui('analysis.type')} value={type} onChange={event => setType(event.target.value)}><option value="">{ui('analysis.type')} · {ui('analysis.all')}</option>{typeOptions.map(value => <option value={value} key={value}>{typeLabel(value)}</option>)}</select>
      <select aria-label={ui('fleetTech.nation')} value={nation} onChange={event => setNation(event.target.value)}><option value="">{ui('fleetTech.nation')} · {ui('analysis.all')}</option>{nationOptions.map(([id, label]) => <option value={id} key={id}>{nationLabel(id, label)}</option>)}</select>
      <select aria-label={ui('analysis.rarity')} value={rarity} onChange={event => setRarity(event.target.value)}><option value="">{ui('analysis.rarity')} · {ui('analysis.all')}</option>{[...rarityRank].reverse().map(value => <option value={value} key={value}>{tr(`rarity.${value}`)}</option>)}</select>
      <select aria-label={ui('analysis.breakthrough')} value={fullStar} onChange={event => setFullStar(event.target.value as '' | 'yes' | 'no')}><option value="">{ui('analysis.breakthrough')} · {ui('analysis.all')}</option><option value="yes">{ui('analysis.fullStarYes')}</option><option value="no">{ui('analysis.fullStarNo')}</option></select>
    </div>
    <div className="fleet-candidate-ranges">
      <div className="fleet-candidate-range">
        <span>{ui('rotation.levelRange')}</span>
        <Input type="number" min={1} max={125} inputMode="numeric" aria-label={`${ui('rotation.levelRange')} ${ui('rotation.minPlaceholder')}`} placeholder={ui('rotation.minPlaceholder')} value={minLevel} onChange={event => setMinLevel(event.target.value)}/>
        <span aria-hidden="true">–</span>
        <Input type="number" min={1} max={125} inputMode="numeric" aria-label={`${ui('rotation.levelRange')} ${ui('rotation.maxPlaceholder')}`} placeholder={ui('rotation.maxPlaceholder')} value={maxLevel} onChange={event => setMaxLevel(event.target.value)}/>
      </div>
      <div className="fleet-candidate-range">
        <span>{ui('rotation.affinityRange')}</span>
        <Input type="number" min={0} max={200} inputMode="numeric" aria-label={`${ui('rotation.affinityRange')} ${ui('rotation.minPlaceholder')}`} placeholder={ui('rotation.minPlaceholder')} value={minAffinity} onChange={event => setMinAffinity(event.target.value)}/>
        <span aria-hidden="true">–</span>
        <Input type="number" min={0} max={200} inputMode="numeric" aria-label={`${ui('rotation.affinityRange')} ${ui('rotation.maxPlaceholder')}`} placeholder={ui('rotation.maxPlaceholder')} value={maxAffinity} onChange={event => setMaxAffinity(event.target.value)}/>
      </div>
      <label><input type="checkbox" checked={lowLevel} onChange={event => setLowLevel(event.target.checked)}/>{ui('rotation.levelFilter')}</label>
      <label><input type="checkbox" checked={lowAffinity} onChange={event => setLowAffinity(event.target.checked)}/>{ui('rotation.affinityFilter')}</label>
      <label><input type="checkbox" checked={freeOnly} onChange={event => setFreeOnly(event.target.checked)}/>{ui('rotation.excludeAssigned')}</label>
      <label><input type="checkbox" checked={availableOnly} onChange={event => setAvailableOnly(event.target.checked)}/>{ui('rotation.availableOnly')}</label>
    </div>
    <div className="fleet-candidate-toolbar">
      <span className="muted">{ui('rotation.visibleSummary', {visible: visible.length, eligible: eligibleCount})}</span>
      <div className="fleet-candidate-toolbar-actions">
        <Button type="button" size="sm" variant="outline" disabled={disabled || !addable.length || queue.length >= 100} onClick={addAllVisible}>{ui('rotation.addVisible')}</Button>
        <Button type="button" size="sm" variant="outline" disabled={disabled || !queue.length} onClick={() => setQueue([])}>{ui('rotation.clearQueue')}</Button>
      </div>
    </div>
    <div className="fleet-candidate-content"><div className="fleet-candidate-cards">{visible.map(({ship, info}) => {
      const name = displayName(ship.name), selected = names.has(ship.name)
      const unavailable = isUnavailable(ship)
      const artwork = shipCardArtwork(ship.group_type, ship.form === 'retrofit', ship.rarity, info?.nationality, undefined, language)
      return <button className={`fleet-member-card fleet-candidate-card${selected ? ' is-selected' : ''}`} type="button" aria-label={`${name} #${ship.id}`} aria-pressed={selected} title={unavailable ? ui('rotation.candidateUnavailable') : name} disabled={disabled || unavailable || !selected && queue.length >= 100} key={ship.id} onClick={() => toggle(ship)}>
        <div className="fleet-member-art" style={{backgroundImage: `url("${artwork.background}")`}}><RemoteImage src={artwork.portrait} fallbackSrc={unknownShipPortrait} alt="" loading="lazy" frameClassName="fleet-member-image"/><div className="fleet-member-art-footer"><span className="fleet-member-level"><small>Lv.</small>{ship.level}</span></div></div>
        <div className="fleet-member-body"><h4>{name}</h4><small>#{ship.id}{ship.affinity != null ? ` · ${ui('analysis.affinity')} ${ship.affinity}` : ''}{selected ? ' ✓' : ''}</small></div>
      </button>
    })}</div>
    <aside className="fleet-candidate-queue"><h3>{ui('rotation.queue')} ({queue.length})</h3><ol>{queue.map((item, index) => {const canonical = candidateName(item), name = displayName(canonical), queuedShip = shipByName.get(canonical); return <li key={canonical}><span>{name}</span>{queuedShip && <small className="muted">Lv.{queuedShip.level}</small>}<Button size="icon" variant="ghost" aria-label={`${ui('rotation.moveUp')} ${name}`} disabled={disabled || index === 0} onClick={() => setQueue(moveCandidate(queue, index, -1))}><ArrowUp size={14}/></Button><Button size="icon" variant="ghost" aria-label={`${ui('rotation.moveDown')} ${name}`} disabled={disabled || index === queue.length - 1} onClick={() => setQueue(moveCandidate(queue, index, 1))}><ArrowDown size={14}/></Button><Button size="icon" variant="ghost" aria-label={`${ui('rotation.removeCandidate')} ${name}`} disabled={disabled} onClick={() => setQueue(queue.filter((_, at) => at !== index))}><X size={14}/></Button></li>})}</ol></aside></div>
    <p className="muted">{ui('rotation.queueLimit')}</p><Button disabled={disabled} onClick={() => {onApply(queue); onClose()}}>{ui('rotation.confirmCandidates')}</Button>
    </>}
  </Modal>
}
