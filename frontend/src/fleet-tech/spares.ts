/**
 * @fileoverview 重复舰船的备用副本：同一群组保留最佳副本，其余副本供批量选择。
 */

type Copy = {id: number; group_type: number | null; level: number | ''; form?: 'base' | 'retrofit' | null; review?: boolean}

/** 与「仅显示最佳副本」筛选一致：等级高者优先，同级改造优先，再按序号小者优先。 */
export function betterCopy(row: Copy, previous: Copy) {
  const level = Number(row.level || 0), before = Number(previous.level || 0)
  if (level !== before) return level > before
  const retrofit = row.form === 'retrofit', previousRetrofit = previous.form === 'retrofit'
  if (retrofit !== previousRetrofit) return retrofit
  return row.id < previous.id
}

/**
 * 每个已确认群组中除最佳副本外的其余副本 id。
 * 身份未确认（待核对或无群组）的记录不参与，避免误选唯一的那一艘。
 */
export function spareCopies(rows: Copy[], deleted: readonly number[] = []): number[] {
  const best = new Map<number, Copy>()
  const confirmed = rows.filter(row => row.group_type != null && !row.review && !deleted.includes(row.id))
  for (const row of confirmed) {
    const previous = best.get(row.group_type!)
    if (!previous || betterCopy(row, previous)) best.set(row.group_type!, row)
  }
  return confirmed.filter(row => best.get(row.group_type!)?.id !== row.id).map(row => row.id)
}
