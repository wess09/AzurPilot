import {describe, expect, it} from 'vitest'
import {spareCopies} from './spares'

const copy = (id: number, group_type: number | null, level: number, extra: {form?: 'base' | 'retrofit'; review?: boolean} = {}) =>
  ({id, group_type, level, ...extra})

describe('spareCopies', () => {
  it('keeps the best copy of each ship and selects the rest', () => {
    const rows = [copy(1, 100, 125), copy(2, 100, 1), copy(3, 100, 1), copy(4, 200, 90), copy(5, 300, 1)]
    expect(spareCopies(rows)).toEqual([2, 3])
  })

  it('prefers the retrofit, then the lower id, at the same level', () => {
    expect(spareCopies([copy(7, 100, 100), copy(8, 100, 100, {form: 'retrofit'})])).toEqual([7])
    expect(spareCopies([copy(9, 100, 50), copy(4, 100, 50)])).toEqual([9])
  })

  it('leaves out unconfirmed records and already deleted copies', () => {
    const rows = [copy(1, 100, 125), copy(2, 100, 1, {review: true}), copy(3, null, 1), copy(4, null, 1), copy(5, 100, 1)]
    expect(spareCopies(rows)).toEqual([5])
    expect(spareCopies(rows, [1])).toEqual([])
  })
})
