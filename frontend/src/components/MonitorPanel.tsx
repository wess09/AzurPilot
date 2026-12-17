/**
 * @fileoverview 模拟器画面监控与截图捕获面板组件。
 */

import { memo, useEffect, useMemo, useState } from 'react'
import { Download, Image, Terminal } from 'lucide-react'
import { api } from '../api/client'
import type { LogEntry, Preview } from '../api/types'
import { useApp } from '../app/context'
import { Empty, Panel } from './ui'
import { LogPanel, LOG_LINE_RE, PURE_RULE_RE, RULE_RE } from './LogPanel'
import { SegmentedControl } from './SegmentedControl'

/** 截图视图顶部展示的日志条数，够看清当前进度即可，再多会挤掉画面。 */
export const RECENT_LOG_LINES = 3

/** 监控视图的单行日志摘要。 */
export interface CompactLine {
  /** 来源日志条目 id，用于去重与合并。 */
  id: number
  /** 小写等级。 */
  level: string
  /** 时间文本；分割线摘要没有时间，为空串。 */
  time: string
  /** 摘要正文或分割线标题。 */
  text: string
}

/**
 * 把一条渲染后的日志压成单行摘要。
 *
 * 纯分割线没有信息量，返回 null 由调用方丢弃。
 */
export function compactLine(entry: LogEntry): CompactLine | null {
  const raw = entry.text.replace(/[\r\n]+/g, ' ').trim()
  if (!raw || PURE_RULE_RE.test(raw)) return null
  const rule = RULE_RE.exec(raw)
  const ruleTitle = rule?.[1]
  if (rule && ruleTitle !== undefined) return {id: entry.id, level: entry.level.toLowerCase(), time: '', text: ruleTitle}
  const log = LOG_LINE_RE.exec(raw)
  const level = log?.[1]
  const date = log?.[2]
  const time = log?.[3]
  const message = log?.[4]
  if (log && level !== undefined && time !== undefined && message !== undefined) {
    return {id: entry.id, level: level.toLowerCase(), time: `${date ? `${date} ` : ''}${time}`, text: message}
  }
  // Traceback 等原始行格式不固定，整体折成一行。
  return {id: entry.id, level: entry.level.toLowerCase(), time: '', text: raw}
}

/** 按 id 合并增量，服务端重置游标时整体替换，最后只保留尾部若干条。 */
export function mergeLines(previous: CompactLine[], entries: (LogEntry | CompactLine)[], reset: boolean): CompactLine[] {
  const byId = new Map((reset ? [] : previous).map(line => [line.id, line]))
  entries.forEach(entry => {
    const line = 'time' in entry ? entry : compactLine(entry)
    if (line) byId.set(line.id, line)
  })
  return [...byId.values()].sort((a, b) => a.id - b.id).slice(-RECENT_LOG_LINES)
}

/**
 * 截图视图顶部的最近日志。
 *
 * 只读展示最后几条，不参与日志视图的搜索、级别筛选与清空，
 * 也不影响日志视图已滚到的位置。
 */
function RecentLogs({entries}: {entries: LogEntry[]}) {
  const {ui} = useApp()
  const lines = useMemo(() => {
    // LogPanel 已按 id 排序去重。只解析末尾三条有效日志，不重建整份历史。
    const recent: CompactLine[] = []
    for (let i = entries.length - 1; i >= 0 && recent.length < RECENT_LOG_LINES; i--) {
      const entry = entries[i]
      const line = entry && compactLine(entry)
      if (line) recent.push(line)
    }
    return recent.reverse()
  }, [entries])
  if (!lines.length) return null
  return <div className="preview-log" aria-label={ui('monitor.recentLogs')}>
    {lines.map(line => <div className="preview-log-line" key={line.id} title={line.text}>
      <span className={`log-lvl lvl-${line.level}`}>{line.level.toUpperCase()}</span>
      {line.time && <span className="preview-log-ts">{line.time}</span>}
      <span className="preview-log-msg">{line.text}</span>
    </div>)}
  </div>
}

const jpegPrefix = 'data:image/jpeg;base64,'

// 只把短期 blob URL 交给 DOM；频繁变化的 data URL 会被浏览器的资源缓存继续持有。
function previewUrl(image: string | null) {
  if (!image?.startsWith(jpegPrefix) || typeof URL.createObjectURL !== 'function') return image
  const encoded = image.slice(jpegPrefix.length)
  try {
    const decoder = Uint8Array as typeof Uint8Array & {fromBase64?: (data: string) => Uint8Array<ArrayBuffer>}
    let bytes: Uint8Array<ArrayBuffer>
    if (decoder.fromBase64) bytes = decoder.fromBase64(encoded)
    else {
      const binary = atob(encoded)
      bytes = new Uint8Array(binary.length)
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i)
    }
    return URL.createObjectURL(new Blob([bytes], {type: 'image/jpeg'}))
  } catch {
    return image
  }
}

/**
 * 监控面板：日志视图与截图视图二选一。
 *
 * 切到截图视图才开启预览流，离开视图或卸载即关闭；截图顶部常驻最近几条日志，
 * 画面占满面板时仍能看清当前进度。
 *
 * @param instance 目标实例名，预览事件与日志订阅都按它过滤。
 */
export const MonitorPanel = memo(function MonitorPanel({instance}: {instance: string}) {
  const [view, setView] = useState('logs')
  const [image, setImage] = useState<string | null>(null)
  const [entries, setEntries] = useState<LogEntry[]>([])
  const {setPreviewEnabled, ui} = useApp()
  useEffect(() => {
    setImage(null)
    if (view !== 'preview') {
      setEntries([])
      return
    }
    let ownedUrl: string | undefined
    const release = () => {
      if (ownedUrl) URL.revokeObjectURL(ownedUrl)
      ownedUrl = undefined
    }
    // 隐藏标签页不再接收和解码截图；恢复订阅时后端会立即推送最新帧。
    const syncVisibility = () => {
      setPreviewEnabled(!document.hidden)
      if (document.hidden) {
        release()
        setImage(null)
      }
    }
    document.addEventListener('visibilitychange', syncVisibility)
    syncVisibility()
    const unsubscribe = api.onEvent(event => {
      if (event.topic !== 'preview' || document.hidden) return
      const frame = event.data as Preview
      if (frame.instance !== instance) return
      const url = previewUrl(frame.image)
      release()
      if (url && url !== frame.image) ownedUrl = url
      setImage(url)
    })
    return () => {
      document.removeEventListener('visibilitychange', syncVisibility)
      setPreviewEnabled(false)
      unsubscribe()
      release()
    }
  }, [view, instance, setPreviewEnabled])
  return <Panel className="monitor-panel"><div className="monitor-tabs" aria-label={ui('monitor.title')}>
    <SegmentedControl label={ui('monitor.view')} value={view} onChange={setView} options={[
      {value: 'logs', label: <><Terminal size={15}/>{ui('monitor.logs')}</>},
      {value: 'preview', label: <><Image size={15}/>{ui('monitor.preview')}</>},
    ]}/>
    {view === 'preview' && image && <a className="text-button" href={image} download={`${instance}-screenshot.jpg`}><Download size={14}/>{ui('monitor.saveScreenshot')}</a>}
  </div>
    <div className="monitor-view" hidden={view !== 'logs'}><LogPanel key={instance} active={view === 'logs'} onEntries={view === 'preview' ? setEntries : undefined}/></div>
    <div className="monitor-view" hidden={view !== 'preview'}>
      {view === 'preview' && <RecentLogs entries={entries}/>}
      <div className="preview-stage"><div className="preview-screen">{view === 'preview' && image ? <img src={image} alt={ui('monitor.screenshotAlt')} data-image-loading="skip"/> : <Empty icon={<Image size={42}/>} title={ui('monitor.waitingScreenshot')}>{ui('monitor.screenshotHint')}</Empty>}</div></div>
    </div>
  </Panel>
})
