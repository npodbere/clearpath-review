import type { Flag } from '../api/types'

export type Segment = { text: string; from: number; to: number; flagIds: number[] }

/**
 * Splits the copy into runs of text, each with the flags that cover it, so overlapping flags
 * (different rules on the same words) both show. Positions from the API count Unicode code
 * points, like Python; JavaScript strings count UTF-16 units, so an emoji before a flag would
 * shift every highlight if the string were sliced directly. We slice by code points instead.
 */
export function segments(copy: string, flags: Flag[]): Segment[] {
  const chars = Array.from(copy)
  const placed = flags.filter((f) => f.start !== null && f.end !== null && f.start < f.end && f.end <= chars.length)
  const cuts = new Set<number>([0, chars.length])
  for (const f of placed) {
    cuts.add(f.start!)
    cuts.add(f.end!)
  }
  const points = [...cuts].sort((a, b) => a - b)
  const result: Segment[] = []
  for (let i = 0; i < points.length - 1; i++) {
    const [from, to] = [points[i], points[i + 1]]
    if (from === to) continue
    const flagIds = placed.filter((f) => f.start! <= from && to <= f.end!).map((f) => f.id)
    result.push({ text: chars.slice(from, to).join(''), from, to, flagIds })
  }
  return result
}

/** Whole-copy flags first, then in reading order, as the API sends them. Numbers match the
 * small markers in the copy, so a flag can be found without relying on color. */
export function numbered(flags: Flag[]): Map<number, number> {
  return new Map(flags.map((f, i) => [f.id, i + 1]))
}
