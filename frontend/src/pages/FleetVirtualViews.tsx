import './FleetVirtualViews.css'
import {cloneElement, Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState, type ComponentProps, type ReactElement, type ReactNode} from 'react'
import {defaultRangeExtractor, useVirtualizer} from '@tanstack/react-virtual'
import {useFleetVirtualizer} from '../fleet-tech/use-fleet-virtualizer'
import {TableBody} from '../components/ui/table'

type Item = {id: number | string}
type ViewProps<T extends Item> = {items: T[]; renderItem: (item: T) => ReactElement; resetKey: string; focusId?: string | null}

/** Keep one measured item per row and put large lists in their own scrollport. */
export function FleetVirtualList<T extends Item>({items, renderItem, rowHeight, label}: Pick<ViewProps<T>, 'items' | 'renderItem'> & {rowHeight: number; label: string}) {
  const scrollport = useRef<HTMLDivElement>(null)
  const [focused, setFocused] = useState<Item['id'] | undefined>()
  const focusedIndex = focused === undefined ? -1 : items.findIndex(item => item.id === focused)
  const rangeExtractor = useCallback((range: Parameters<typeof defaultRangeExtractor>[0]) => {
    const indexes = defaultRangeExtractor(range)
    if (focusedIndex >= 0 && !indexes.includes(focusedIndex)) indexes.push(focusedIndex)
    return indexes.sort((a, b) => a - b)
  }, [focusedIndex])
  const getItemKey = useCallback((index: number) => items[index]!.id, [items])
  const estimateSize = useCallback(() => rowHeight, [rowHeight])
  const enabled = items.length >= 40
  const virtualizer = useVirtualizer<HTMLDivElement, HTMLDivElement>({
    count: items.length, getItemKey, estimateSize, rangeExtractor, enabled, overscan: 2,
    getScrollElement: () => scrollport.current, useFlushSync: false, useAnimationFrameWithResizeObserver: true,
  })
  if (!enabled) return <>{items.map(renderItem)}</>
  const rows = virtualizer.getVirtualItems()
  return <div ref={scrollport} className="fleet-virtual-list" role="region" aria-label={label} tabIndex={0}>
    <div className="ledger-card-virtual" style={{height: virtualizer.getTotalSize()}}
      onFocusCapture={event => {
        const row = (event.target as HTMLElement).closest<HTMLElement>('[data-index]')
        if (row?.parentElement === event.currentTarget) setFocused(items[Number(row.dataset.index)]?.id)
      }}
      onBlurCapture={event => {if (!event.currentTarget.contains(event.relatedTarget)) setFocused(undefined)}}>
      {(rows.length ? rows : [{index: 0, key: getItemKey(0), start: 0}]).map(row =>
        <div key={row.key} ref={virtualizer.measureElement} data-index={row.index} className="ledger-card-virtual-row"
          style={{transform: `translateY(${row.start}px)`}}>
          {renderItem(items[row.index]!)}
        </div>)}
    </div>
  </div>
}

export function FleetCardGrid<T extends Item>({items, renderItem, resetKey, focusId, label, gridClassName = '', rowHeight = 420}: ViewProps<T> & {label: string; gridClassName?: string; rowHeight?: number}) {
  const content = useRef<HTMLDivElement>(null)
  const [layout, setLayout] = useState({columns: 1, gap: 16})
  const {virtualizer, enabled, ready, margin} = useFleetVirtualizer<HTMLDivElement>(content, {
    count: Math.ceil(items.length / layout.columns), estimateSize: () => rowHeight, gap: layout.gap, enabled: items.length >= 40,
    getItemKey: index => `${layout.columns}:${items[index * layout.columns]?.id}`, resetKey,
  })
  useLayoutEffect(() => {
    if (!enabled || !content.current) return
    const measure = () => {
      const row = content.current!.querySelector('.ledger-card-grid')
      if (!row) return
      const style = getComputedStyle(row)
      const columns = style.gridTemplateColumns.split(' ').length
      const gap = parseFloat(style.rowGap) || 0
      setLayout(previous => previous.columns === columns && previous.gap === gap ? previous : {columns, gap})
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(content.current)
    return () => observer.disconnect()
  }, [enabled])
  useLayoutEffect(() => {virtualizer.measure()}, [layout.columns, virtualizer])
  const focusIndex = items.findIndex(item => String(item.id) === focusId)
  useEffect(() => {
    if (ready && focusIndex >= 0) virtualizer.scrollToIndex(Math.floor(focusIndex / layout.columns), {align: 'auto'})
  }, [focusIndex, ready, layout.columns, virtualizer])
  if (!enabled) return <div ref={content} className={`ledger-card-grid ${gridClassName}`} role="region" aria-label={label} data-item-count={items.length}>{items.map(renderItem)}</div>
  const rows = virtualizer.getVirtualItems()
  return <div ref={content} className="ledger-card-virtual" role="region" aria-label={label} data-item-count={items.length} style={{height: virtualizer.getTotalSize()}}>
    {(rows.length ? rows : items.length ? [{index: 0, key: 'initial', start: margin}] : []).map(row => <div key={row.key} ref={virtualizer.measureElement} data-index={row.index} className={`ledger-card-grid ledger-card-virtual-row ${gridClassName}`} style={{transform: `translateY(${row.start - margin}px)`}}>
      {items.slice(row.index * layout.columns, (row.index + 1) * layout.columns).map(renderItem)}
    </div>)}
  </div>
}

export function FleetTableBody<T extends Item>({items, renderItem, resetKey, focusId, columns}: ViewProps<T> & {columns: number}) {
  const content = useRef<HTMLTableSectionElement>(null)
  const [focused, setFocused] = useState<number | null>(null)
  const rangeExtractor = useCallback((range: Parameters<typeof defaultRangeExtractor>[0]) => {
    const indexes = defaultRangeExtractor(range)
    if (focused != null && focused < items.length && !indexes.includes(focused)) indexes.push(focused)
    return indexes.sort((a, b) => a - b)
  }, [focused, items.length])
  const {virtualizer, enabled, ready, margin} = useFleetVirtualizer<HTMLTableRowElement>(content, {
    count: items.length, estimateSize: () => 64, getItemKey: index => items[index]!.id, rangeExtractor, resetKey,
  })
  const focusIndex = items.findIndex(item => String(item.id) === focusId)
  useEffect(() => {
    if (ready && focusIndex >= 0) virtualizer.scrollToIndex(focusIndex, {align: 'auto'})
  }, [focusIndex, ready, virtualizer])
  const focusMounted = virtualizer.getVirtualItems().some(row => row.index === focusIndex)
  useEffect(() => {
    if (ready && focusMounted) content.current?.querySelector<HTMLElement>(`tr[data-index="${focusIndex}"]`)?.scrollIntoView({block: 'nearest'})
  }, [ready, focusMounted, focusIndex])
  const rows: ReactNode[] = []
  if (enabled) {
    let end = 0
    const spacer = (key: string, height: number) => {if (height > 0) rows.push(<tr key={key} aria-hidden="true" data-virtual-spacer=""><td colSpan={columns} style={{height, padding: 0, border: 0}}/></tr>)}
    for (const row of virtualizer.getVirtualItems()) {
      const start = row.start - margin
      spacer(`gap-${row.index}`, start - end)
      rows.push(<Fragment key={row.key}>{cloneElement(renderItem(items[row.index]!) as ReactElement<ComponentProps<'tr'>>, {ref: virtualizer.measureElement, 'data-index': row.index, 'aria-rowindex': row.index + 2} as ComponentProps<'tr'>)}</Fragment>)
      end = row.end - margin
    }
    spacer('end', virtualizer.getTotalSize() - end)
  }
  return <TableBody ref={content} data-item-count={items.length} onFocusCapture={event => {const row = (event.target as HTMLElement).closest<HTMLTableRowElement>('tr[data-index]'); if (row) setFocused(Number(row.dataset.index))}} onBlurCapture={event => {if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setFocused(null)}}>
    {enabled ? rows : items.map(renderItem)}
  </TableBody>
}
