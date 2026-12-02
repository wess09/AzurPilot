/**
 * @fileoverview 侧栏的「配置项命中」分组。
 *
 * 侧栏任务搜索使用这份实现：
 * 任务名由各自本地过滤，页面里的文字统一走这个分组查后端索引。
 */

import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { usePageRead } from '../app/usePageRead'
import { useApp, useConnection } from '../app/context'
import { setSearchTarget } from '../app/searchTarget'
import { ownerTaskOf, ownerTaskOfGroup } from './taskNavItems'
import type { SearchContentHit } from '../api/types'
import {FleetVirtualList} from '../pages/FleetVirtualViews'

/** 命中项分两类：卡片（三级标题）与配置项；卡片命中没有配置项键。 */
type Hit = SearchContentHit & {card?: boolean}
const hitKey = (hit: Hit) => `${hit.card ? 'group' : 'option'}.${hit.task}.${hit.key}`

/** 侧栏搜索的配置项命中列表：关键词防抖 200ms 后查后端索引，点击命中跳到所属任务页并定位。查询失败静默清空；关键词为空或无命中时不渲染。 */
export function SearchHits({search, onNavigate}: {search: string; onNavigate?: () => void}) {
  const {schema, ui} = useApp()
  const {instance} = useParams()
  const navigate = useNavigate()
  const base = instance ? `/i/${instance}` : ''
  const connection = useConnection()
  const keyword = search.trim()
  const [settledKeyword, setSettledKeyword] = useState('')
  useEffect(() => {
    if (!keyword) {
      setSettledKeyword('')
      return
    }
    const timer = window.setTimeout(() => setSettledKeyword(keyword), 200)
    return () => window.clearTimeout(timer)
  }, [keyword])

  const load = useCallback(() => api.request('search.content', {query: keyword}), [keyword])
  const {data, error} = usePageRead(keyword, !!keyword && settledKeyword === keyword && connection === 'ready', load)
  if (!keyword || settledKeyword !== keyword || !data || error) return null
  const hits: Hit[] = [...(data.groups ?? []).map(hit => ({...hit, card: true})), ...(data.options ?? [])]

  /** 打开一条命中项：跳到它所属的任务页，并请配置页滚动定位到该项；卡片命中定位到整张卡片。 */
  function openHit(hit: Hit) {
    const args = schema?.args ?? {}
    const task = hit.card ? ownerTaskOfGroup(args, hit.task) : ownerTaskOf(args, hit.task, hit.key)
    if (!task) return
    setSearchTarget(hit.card ? `${task}.${hit.task}` : `${task}.${hit.task}.${hit.key}`)
    navigate(`${base}/task/${task}`)
    onNavigate?.()
  }

  /* 没有命中就不渲染：任务名过滤已由侧栏树自己完成，空态提示只会增加噪音。 */
  if (!hits.length) return null

  return (
    <div className="nav-search-hits">
      <div className="sidebar-label">{ui('nav.searchConfigGroup')}</div>
      <FleetVirtualList items={hits} getKey={hitKey} rowHeight={64} gap={2} resetKey={keyword}
        className="nav-search-hit-scroll" label={ui('nav.searchConfigGroup')} renderItem={hit => (
        <button
          key={hitKey(hit)}
          type="button"
          className="nav-search-hit"
          onClick={() => openHit(hit)}
        >
          <span className="nav-search-hit-label">{hit.label || hit.key}</span>
          <span className="nav-search-hit-path">{hit.card ? hit.task : `${hit.task}.${hit.key}`}</span>
          {hit.help && <span className="nav-search-hit-help">{hit.help}</span>}
        </button>
      )}/>
    </div>
  )
}
