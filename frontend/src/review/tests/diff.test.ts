import { describe, expect, it } from 'vitest'
import { diffWords } from '../diff'

const show = (before: string, after: string) => diffWords(before, after).map((p) => `${p.kind[0]}:${p.text}`)

describe('diffWords', () => {
  it('marks nothing when the text is the same', () => {
    expect(show('Rates as low as 5.99%.', 'Rates as low as 5.99%.')).toEqual(['s:Rates as low as 5.99%.'])
  })

  it('marks an added phrase', () => {
    expect(show('Rates as low as 5.99%.', 'Rates as low as 5.99% APR.')).toEqual(['s:Rates as low as ', 'r:5.99%.', 'a:5.99% APR.'])
  })

  it('marks removed words and keeps the rest', () => {
    expect(show('Act now! Offer ends soon.', 'Offer ends soon.')).toEqual(['r:Act now! ', 's:Offer ends soon.'])
  })

  it('finds unchanged words between two edits', () => {
    expect(show('Rates from 5.99%. Act now!', 'Rates from 4.99%. Act today!')).toEqual([
      's:Rates from ',
      'r:5.99%.',
      'a:4.99%.',
      's: Act ',
      'r:now!',
      'a:today!',
    ])
  })

  it('keeps line breaks', () => {
    const parts = diffWords('Line one\nLine two', 'Line one\nLine two\nLine three')
    expect(parts.map((p) => p.text).join('')).toBe('Line one\nLine two\nLine three')
    expect(parts.at(-1)).toEqual({ kind: 'added', text: '\nLine three' })
  })

  it('always rebuilds both texts exactly', () => {
    const before = 'Guaranteed approval! No credit check. Just $199/month.'
    const after = 'Check your rate in minutes. Just $199/month at 9.99% APR. Subject to credit approval.'
    const parts = diffWords(before, after)
    expect(parts.filter((p) => p.kind !== 'added').map((p) => p.text).join('')).toBe(before)
    expect(parts.filter((p) => p.kind !== 'removed').map((p) => p.text).join('')).toBe(after)
  })

  it('shows a huge rewrite as one replacement instead of freezing', () => {
    const before = Array.from({ length: 3000 }, (_, i) => `a${i}`).join(' ')
    const after = Array.from({ length: 3000 }, (_, i) => `b${i}`).join(' ')
    expect(diffWords(before, after).map((p) => p.kind)).toEqual(['removed', 'added'])
  })
})
