/** 库存详情按物品标识读取历史，复用统计页的图表、时间筛选与原始记录表。 */
import {lazy, Suspense, useCallback, useMemo, useSyncExternalStore, type ReactNode} from 'react'
import {api} from '../api/client'
import {useApp, useConnection} from '../app/context'
import {getStatisticsPrefs, getStatisticsPrefsVersion, subscribeStatisticsPrefs} from '../app/statisticsPrefs'
import {usePageRead} from '../app/usePageRead'
import {buildSeriesView, normalizeReport} from './statisticsData'
import {localizeReport} from './statisticsText'
import {StatisticsTable} from './StatisticsTable'
import {Empty, ErrorBox, Loading} from './ui'

const StatisticsChart = lazy(() => import('./StatisticsChart').then(module => ({default: module.StatisticsChart})))

export type StorageHistoryRange = {days: number; month: string; period: 'day' | 'week' | 'month'}

export function StorageItemHistory({instance, icon, range, controls}: {
  instance: string; icon: string; range: StorageHistoryRange; controls?: ReactNode
}) {
  const {ui, language} = useApp()
  const connection = useConnection()
  const {days, month, period} = range
  const request = useCallback(async () => normalizeReport(await api.request('statistics.report', {
    instance, category: 'storage', days, month, period, include_series: true, storage_item: icon,
  })), [instance, icon, days, month, period])
  const {data, error, reload} = usePageRead(JSON.stringify([instance, icon, days, month, period]), connection === 'ready', request)
  useSyncExternalStore(subscribeStatisticsPrefs, getStatisticsPrefsVersion, getStatisticsPrefsVersion)
  const prefs = getStatisticsPrefs()
  const series = useMemo(() => data ? localizeReport(data, language).series : [], [data, language])
  const view = useMemo(() => buildSeriesView(series, {
    selectedKeys: series.map(item => item.key), mode: prefs.chartMode, bucket: prefs.bucket,
    from: prefs.rangeFrom, to: prefs.rangeTo,
  }), [series, prefs.chartMode, prefs.bucket, prefs.rangeFrom, prefs.rangeTo])
  return <div className="inventory-detail-history">
    {controls}
    {error ? <ErrorBox message={error} retry={reload}/> : !data ? <Loading/> : <>
      <Suspense fallback={<Loading/>}>
        {series.length ? <StatisticsChart series={series} category="storage-item" heading={ui('warehouse.history')} showPicker={false} showSummary={false}/>
          : <Empty title={ui('stats.noRecords')}/>}
      </Suspense>
      <StatisticsTable data={{title: ui('warehouse.records'), columns: [ui('stats.time'), ui('warehouse.amount'), ui('stats.source')],
        rows: view.mergedRows, defaultSort: {index: 0, descending: true}}} rows={10}/>
    </>}
  </div>
}
