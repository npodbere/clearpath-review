import type { Flag, FlagStatus } from '../api/types'
import { FLAG_STATUS } from '../review/labels'
import { segments } from '../review/highlights'
import styles from '../scss/components/CopyView.module.scss'

type Props = {
  copy: string
  flags: Flag[]
  numbers: Map<number, number>
  selected: number | null
  onSelect: (flagId: number) => void
}

const RANK: Record<FlagStatus, number> = { open: 2, accepted: 1, dismissed: 0 }

/** The copy exactly as written, with each flagged phrase highlighted and numbered. A highlight is
 * a button: clicking it (or Enter) selects its flag in the list. */
export default function CopyView({ copy, flags, numbers, selected, onSelect }: Props) {
  const byId = new Map(flags.map((f) => [f.id, f]))
  return (
    <div className={styles.copy} aria-label="Copy under review">
      {segments(copy, flags).map((seg) => {
        if (seg.flagIds.length === 0) return <span key={seg.from}>{seg.text}</span>
        const covering = seg.flagIds.map((id) => byId.get(id)!)
        // Overlapping flags: show the one that most needs attention.
        const shown = covering.reduce((a, b) => (RANK[b.status] > RANK[a.status] ? b : a))
        const endsHere = covering.filter((f) => f.end === seg.to)
        const label = covering.map((f) => `Flag ${numbers.get(f.id)}: ${f.title} (${FLAG_STATUS[f.status].toLowerCase()})`).join('; ')
        return (
          <span key={seg.from}>
            <button
              type="button"
              className={`${styles.highlight} ${styles[shown.status]} ${covering.some((f) => f.id === selected) ? styles.selected : ''}`}
              onClick={() => onSelect(covering.some((f) => f.id === selected) && covering.length > 1 ? nextAfter(covering, selected) : shown.id)}
              aria-label={`${seg.text}. ${label}`}
              aria-pressed={covering.some((f) => f.id === selected)}
            >
              {seg.text}
            </button>
            {endsHere.map((f) => (
              <sup key={f.id} className={styles.marker} aria-hidden="true">
                {numbers.get(f.id)}
              </sup>
            ))}
          </span>
        )
      })}
    </div>
  )
}

/** Clicking an overlap again moves to the next flag on the same words. */
function nextAfter(covering: Flag[], selected: number | null): number {
  const i = covering.findIndex((f) => f.id === selected)
  return covering[(i + 1) % covering.length].id
}
