import { useEffect, useId, useRef, useState } from 'react'
import type { Flag, FlagDecision } from '../api/types'
import { FLAG_STATUS, SEVERITY } from '../review/labels'
import styles from '../scss/components/FlagCard.module.scss'

type Props = {
  flag: Flag
  number: number
  selected: boolean
  canDecide: boolean
  pending: boolean
  error: string | null
  onSelect: () => void
  onDecide: (decision: FlagDecision, reason?: string) => void
}

export default function FlagCard({ flag, number, selected, canDecide, pending, error, onSelect, onDecide }: Props) {
  const ref = useRef<HTMLElement>(null)
  const [dismissing, setDismissing] = useState(false)
  const [reason, setReason] = useState('')
  const reasonId = useId()

  useEffect(() => {
    if (selected) ref.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  }, [selected])

  function saveDismissal() {
    onDecide('dismiss', reason.trim())
    setDismissing(false)
    setReason('')
  }

  return (
    <article
      ref={ref}
      className={`${styles.card} ${styles[flag.status]} ${selected ? styles.selected : ''}`}
      aria-labelledby={`flag-${flag.id}-title`}
      onClick={onSelect}
    >
      <header className={styles.head}>
        <span className={styles.number} aria-hidden="true">
          {number}
        </span>
        <h3 id={`flag-${flag.id}-title`} className={styles.title}>
          {flag.title}
        </h3>
        <span className={`${styles.severity} ${styles[flag.severity]}`}>{SEVERITY[flag.severity]}</span>
      </header>

      <p className={styles.where}>
        {flag.matched_text === null ? 'Applies to the whole copy' : <q>{flag.matched_text}</q>}
        {flag.source === 'ai' && <span className={styles.tag}>AI suggestion</span>}
        {flag.carried_over && <span className={styles.tag}>Carried over</span>}
      </p>
      <p className={styles.text}>{flag.explanation}</p>
      <p className={styles.text}>
        <span className={styles.label}>Fix: </span>
        {flag.suggested_fix}
      </p>

      <p className={styles.status} role="status">
        <span className={styles.statusName}>{FLAG_STATUS[flag.status]}</span>
        {flag.decided_by && ` by ${flag.decided_by.name}`}
        {flag.decision_reason && <span className={styles.reason}>: “{flag.decision_reason}”</span>}
        {pending && <span className={styles.saving}> · Saving…</span>}
      </p>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      {canDecide && !dismissing && (
        <div className={styles.actions} onClick={(e) => e.stopPropagation()}>
          {flag.status !== 'accepted' && (
            <button type="button" className={styles.accept} disabled={pending} onClick={() => onDecide('accept')}>
              Accept
            </button>
          )}
          {flag.status !== 'dismissed' && (
            <button type="button" className={styles.secondary} disabled={pending} onClick={() => setDismissing(true)}>
              Dismiss…
            </button>
          )}
          {flag.status !== 'open' && (
            <button type="button" className={styles.secondary} disabled={pending} onClick={() => onDecide('reopen')}>
              Reopen
            </button>
          )}
        </div>
      )}

      {canDecide && dismissing && (
        <form
          className={styles.dismiss}
          onClick={(e) => e.stopPropagation()}
          onSubmit={(e) => {
            e.preventDefault()
            if (reason.trim()) saveDismissal()
          }}
        >
          <label htmlFor={reasonId} className={styles.label}>
            Why dismiss it? (internal: the submitter won't see this)
          </label>
          <textarea id={reasonId} value={reason} onChange={(e) => setReason(e.target.value)} rows={2} autoFocus />
          <div className={styles.actions}>
            <button type="submit" className={styles.accept} disabled={!reason.trim() || pending}>
              Dismiss flag
            </button>
            <button type="button" className={styles.secondary} onClick={() => setDismissing(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </article>
  )
}
