/**
 * @fileoverview 舰船显示名：底账与扫描仍以国服目录名为身份，界面按语言显示各服名称。
 */

/** 后端附带的各服舰名；缺失的语言回退到国服目录名。 */
export type ShipNames = Partial<Record<'cn' | 'en' | 'jp' | 'tw', string | null>>

/** 界面语言对应的舰名语言。 */
export function nameLanguage(language: string): keyof ShipNames {
  return language === 'en-US' ? 'en' : language === 'ja-JP' ? 'jp' : language === 'zh-TW' ? 'tw' : 'cn'
}

/** 按界面语言返回显示名；没有本服名称时显示原名。 */
export function shipName(item: {name: string; names?: ShipNames | null}, language: string): string {
  return item.names?.[nameLanguage(language)]?.trim() || item.name
}
