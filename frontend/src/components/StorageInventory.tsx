/**
 * Primary: item artwork and quantity; secondary: name/category; tertiary: scan information.
 * Browsing uses existing theme surfaces, radii and 4/8/12/16/24px spacing; scan remains the page action.
 */
import {useEffect, useMemo, useState, type ReactNode} from 'react'
import {useParams} from 'react-router-dom'
import {LayoutGrid, List, Package, Search} from 'lucide-react'
import type {StatTable} from '../api/types'
import {useApp} from '../app/context'
import {FleetFilterRow} from '../fleet-tech/filters'
import {useFleetPreference} from '../fleet-tech/preferences'
import {withTranslatedKeys} from './statisticsText'
import {localeForLanguage} from '../i18n'
import {FleetCardGrid, FleetTableBody} from '../pages/FleetVirtualViews'
import {resolveIcon} from './StatisticsTable'
import {RemoteImage} from './RemoteImage'
import {useVisibleImage} from './use-visible-image'
import {StorageItemHistory, type StorageHistoryRange} from './StorageItemHistory'
import {Modal} from './ui'
import {Button} from './ui/button'
import {Input} from './official-ui/input'
import {Select, SelectContent, SelectItem, SelectTrigger, SelectValue} from './official-ui/select'
import {Table, TableCell, TableHead, TableHeader, TableRow} from './ui/table'
import './StorageInventory.css'

type InventoryItem = {id: string; icon: string; name: string; group: string; amount: number | null; status: string}

const categoryCodes = withTranslatedKeys({
  '突破部件': 'limitBreak', '装备研发图纸': 'designPlans', '实验计划': 'research', '心智单元': 'cognitive',
  '强化部件': 'parts', '兵装研发材料': 'augment', '纪念品': 'souvenirs', '材料': 'materials',
  '礼物': 'gifts', '礼包': 'packs', '技能教材': 'skillBooks', '科研蓝图': 'researchBlueprints',
  '改造材料': 'retrofit', '经验道具': 'experience', '科技箱': 'techBoxes', '外观装备箱': 'gearSkins',
  '特殊兵装材料': 'augmentModules', '换装道具': 'outfits', '后宅粮食': 'dormFood',
  '喵箱': 'catBoxes', '资源道具': 'resources', '消耗道具': 'consumables',
})

function ItemArtwork({item}: {item: InventoryItem}) {
  const {ref, visible} = useVisibleImage()
  const icon = resolveIcon(item.icon)
  const gift = item.icon.startsWith('storage:templates/TEMPLATE_VALENTINE_GIFT_') && icon?.src.includes('/items/ships/')
  return <span ref={ref} className={`inventory-artwork${gift ? ' is-valentine' : ''}`}>
    {visible && icon ? <>
      {gift && <img className="inventory-gift-background" src={`${import.meta.env.BASE_URL}storage-ui/valentine-background.png`} alt="" draggable={false}/>}
      <RemoteImage frameClassName={gift ? 'inventory-gift-portrait' : undefined} src={icon.src} fallbackSrc={icon.fallbackSrc} alt="" draggable={false} decoding="async"/>
      {gift && <img className="inventory-gift-frame" src={`${import.meta.env.BASE_URL}storage-ui/valentine-frame.png`} alt="" draggable={false}/>}
    </> : <Package aria-hidden="true"/>}
  </span>
}

export function StorageInventory({data, foldControl, editControls, historyRange, historyControls}: {
  data: StatTable; foldControl?: ReactNode; editControls?: ReactNode; historyRange: StorageHistoryRange; historyControls?: ReactNode
}) {
  const {ui, language} = useApp()
  const {instance = ''} = useParams()
  const number = (value: number) => value.toLocaleString(localeForLanguage(language))
  const items = useMemo<InventoryItem[]>(() => data.rows.map((row, index) => ({
    id: `${row[0]}:${index}`, icon: String(row[0] ?? ''), name: String(row[1] ?? ''), group: String(row[2] ?? ''),
    amount: typeof row[3] === 'number' ? row[3] : null, status: String(row[4] ?? ''),
  })), [data.rows])
  const [search, setSearch] = useFleetPreference<string>(instance, 'storage.query', '')
  const [filters, setFilters] = useFleetPreference<Record<string, string[]>>(instance, 'storage.filters', {
    scope: items.some(item => item.amount !== null && item.amount > 0) ? ['owned'] : [],
  })
  // Discard the retired item picker and display switch while retaining category and stock selections.
  useEffect(() => {
    if ('items' in filters || 'display' in filters) setFilters(({category = [], scope = []}) => ({category, scope}))
  }, [filters, setFilters])
  const [filtersOpen, setFiltersOpen] = useFleetPreference<boolean>(instance, 'storage.filtersOpen', false)
  const [sort, setSort] = useFleetPreference<string>(instance, 'storage.sort', 'default')
  const [view, setView] = useFleetPreference<string>(instance, 'storage.view', 'cards')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const groups = useMemo(() => [...new Set(items.map(item => item.group))], [items])
  const owned = items.filter(item => item.amount !== null && item.amount > 0).length
  const matches = (key: string, value: string) => !filters[key]?.length || filters[key].includes(value)
  const shown = useMemo(() => {
    const query = search.trim().toLocaleLowerCase()
    const filtered = items.filter(item => matches('category', categoryCodes[item.group] ?? item.group)
      && matches('scope', item.amount === null ? 'unseen' : item.amount > 0 ? 'owned' : 'zero')
      && (!query || `${item.name} ${item.group}`.toLocaleLowerCase().includes(query)))
    if (sort === 'amount') filtered.sort((a, b) => (b.amount ?? -1) - (a.amount ?? -1))
    if (sort === 'name') filtered.sort((a, b) => a.name.localeCompare(b.name, localeForLanguage(language)))
    return filtered
  }, [items, search, sort, language, filters])
  const selected = items.find(item => item.id === selectedId)
  const resetKey = JSON.stringify([data.title, search, filters, sort, language])
  const activeFilters = (filters.category?.length ?? 0) + (filters.scope?.length ?? 0)
  const clear = () => {setSearch(''); setFilters({})}
  const quantity = (item: InventoryItem) => item.amount === null ? '—' : number(item.amount)
  return <section className="storage-inventory" aria-label={ui('warehouse.title')}>
    <header className="inventory-heading">
      <div><h3>{ui('warehouse.title')}</h3><p>{ui('warehouse.hint')}</p></div>
      <div className="stat-card-actions">{editControls}{foldControl}</div>
    </header>
    <div className="inventory-summary">
      <div><span>{ui('warehouse.owned')}</span><strong>{number(owned)}<small> / {number(items.length)}</small></strong></div>
      <div><span>{ui('warehouse.unseen')}</span><strong>{number(items.filter(item => item.amount === null).length)}</strong></div>
      <div><span>{ui('warehouse.groups')}</span><strong>{number(groups.length)}</strong></div>
    </div>
    <details className="inventory-record-filters" open={filtersOpen}>
      <summary onClick={event => {event.preventDefault(); setFiltersOpen(!filtersOpen)}}>{ui('analysis.filter')}{activeFilters > 0 && ` (${activeFilters})`}</summary>
      {filtersOpen && <section className="ft-filters" aria-label={ui('analysis.filter')}>
        <FleetFilterRow filter="category" label={ui('warehouse.category')} options={groups.map(name => [categoryCodes[name] ?? name, name])} filters={filters} setFilters={setFilters} all={ui('fleetTech.all')}/>
        <FleetFilterRow filter="scope" label={ui('warehouse.scope')} options={[["owned", ui('warehouse.owned')], ["unseen", ui('warehouse.unseen')], ["zero", `${ui('warehouse.amount')} = 0`]]} filters={filters} setFilters={setFilters} all={ui('fleetTech.all')}/>
      </section>}
    </details>
    <div className="inventory-filters">
      <label className="inventory-search"><Search size={16} aria-hidden="true"/><Input type="search" aria-label={ui('warehouse.search')} placeholder={ui('warehouse.search')} value={search} onChange={event => setSearch(event.target.value)}/></label>
      <Button variant="ghost" size="sm" disabled={!activeFilters && !search} onClick={clear}>{ui('warehouse.reset')}</Button>
    </div>
    <div className="inventory-toolbar">
      <span className="inventory-result-count" role="status">{ui('warehouse.count', {count: shown.length})}</span>
      <div className="inventory-view-controls">
        <Select value={sort} onValueChange={setSort}><SelectTrigger aria-label={ui('warehouse.sort')}><SelectValue/></SelectTrigger><SelectContent><SelectItem value="default">{ui('warehouse.defaultOrder')}</SelectItem><SelectItem value="name">{ui('warehouse.byName')}</SelectItem><SelectItem value="amount">{ui('warehouse.byAmount')}</SelectItem></SelectContent></Select>
        <div className="inventory-view-toggle" role="group" aria-label={ui('warehouse.title')}>
          <Button variant={view === 'cards' ? 'secondary' : 'ghost'} size="icon-sm" aria-label={ui('warehouse.cards')} aria-pressed={view === 'cards'} onClick={() => setView('cards')}><LayoutGrid size={16}/></Button>
          <Button variant={view === 'list' ? 'secondary' : 'ghost'} size="icon-sm" aria-label={ui('warehouse.list')} aria-pressed={view === 'list'} onClick={() => setView('list')}><List size={16}/></Button>
        </div>
      </div>
    </div>
    {!shown.length ? <div className="inventory-empty"><Package size={32}/><p>{ui('warehouse.empty')}</p><Button variant="outline" onClick={clear}>{ui('warehouse.reset')}</Button></div>
      : view === 'cards' ? <FleetCardGrid items={shown} resetKey={resetKey} gridClassName="inventory-grid" rowHeight={144} label={ui('warehouse.cards')} renderItem={item => <button type="button" key={item.id} className="inventory-item" onClick={() => setSelectedId(item.id)}>
        <ItemArtwork item={item}/><strong className="inventory-item-name" title={item.name}>{item.name}</strong><span className={`inventory-quantity${item.amount === null ? ' is-unknown' : ''}`}>{item.amount === null ? item.status : quantity(item)}</span>
      </button>}/>
      : <div className="inventory-table"><Table aria-label={ui('warehouse.list')} aria-rowcount={shown.length + 1}><TableHeader><TableRow><TableHead>{data.columns[1]}</TableHead><TableHead>{ui('warehouse.category')}</TableHead><TableHead className="text-right">{ui('warehouse.amount')}</TableHead></TableRow></TableHeader>
        <FleetTableBody items={shown} getKey={item => item.id} resetKey={resetKey} columns={3} renderItem={item => <TableRow key={item.id} className="inventory-table-row"><TableCell><button type="button" className="inventory-table-item" onClick={() => setSelectedId(item.id)}><ItemArtwork item={item}/><span>{item.name}</span></button></TableCell><TableCell>{item.group}</TableCell><TableCell className="text-right tabular-nums">{quantity(item)}{item.amount === null && <small>{item.status}</small>}</TableCell></TableRow>}/>
      </Table></div>}
    {data.note && <details className="inventory-scan-info"><summary>{ui('warehouse.info')}</summary><p>{data.note}</p></details>}
    {selected && <Modal title={selected.name} onClose={() => setSelectedId(null)} className="inventory-detail-modal">
      <div className="inventory-detail"><ItemArtwork item={selected}/><dl><div><dt>{ui('warehouse.amount')}</dt><dd>{quantity(selected)}</dd></div><div><dt>{ui('warehouse.category')}</dt><dd>{selected.group}</dd></div><div><dt>{ui('warehouse.status')}</dt><dd>{selected.status}</dd></div></dl></div>
      <StorageItemHistory key={selected.icon} instance={instance} icon={selected.icon} range={historyRange} controls={historyControls}/>
    </Modal>}
  </section>
}
