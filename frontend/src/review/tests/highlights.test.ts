import { describe, expect, it } from 'vitest'
import { COPY, flag } from '../../tests/fixtures'
import { segments } from '../highlights'

describe('segments', () => {
  it('splits the copy around each flagged phrase', () => {
    const result = segments(COPY, [flag({ id: 1, start: 39, end: 44 })])
    expect(result.map((s) => [s.text, s.flagIds])).toEqual([
      ['Consolidate your debt. Rates as low as ', []],
      ['5.99%', [1]],
      ['. Act now!', []],
    ])
    expect(result.map((s) => s.text).join('')).toBe(COPY)
  })

  it('shows overlapping flags from different rules on the same words', () => {
    const text = 'Guaranteed approval today'
    const result = segments(text, [flag({ id: 1, start: 0, end: 19 }), flag({ id: 2, start: 11, end: 25 })])
    expect(result.map((s) => [s.text, s.flagIds])).toEqual([
      ['Guaranteed ', [1]],
      ['approval', [1, 2]],
      [' today', [2]],
    ])
  })

  it('counts positions in code points, like the server, so emoji do not shift highlights', () => {
    const text = '🔥 Rates as low as 5.99%'
    // The server counts "🔥" as one character: "5.99%" starts at 18.
    const [, highlighted] = segments(text, [flag({ start: 18, end: 23 })])
    expect(highlighted.text).toBe('5.99%')
  })

  it('leaves whole-copy flags and impossible positions out of the text', () => {
    const result = segments('Apply today.', [flag({ id: 1, start: null, end: null }), flag({ id: 2, start: 5, end: 99 })])
    expect(result).toEqual([{ text: 'Apply today.', from: 0, to: 12, flagIds: [] }])
  })
})
