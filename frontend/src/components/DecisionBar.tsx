import * as Dialog from '@radix-ui/react-dialog'
import { useId, useState } from 'react'
import { ApiError } from '../api/client'
import type { Allowed, SubmissionDecision } from '../api/types'
import styles from '../scss/components/DecisionBar.module.scss'

type Props = {
  actions: Record<SubmissionDecision, Allowed>
  /** A flag is saving: wait, so the decision sees its result. */
  busy?: boolean
  onDecide: (decision: SubmissionDecision, notes: { shared: string; internal: string }) => Promise<void>
}

const COPY: Record<SubmissionDecision, { button: string; title: string; confirm: string; sharedLabel: string }> = {
  approve: { button: 'Approve', title: 'Approve this submission?', confirm: 'Approve', sharedLabel: 'Note to the submitter (optional)' },
  request_changes: {
    button: 'Request changes…',
    title: 'Request changes',
    confirm: 'Request changes',
    sharedLabel: 'What should they change? (required unless you confirmed an issue)',
  },
  reject: { button: 'Reject…', title: 'Reject this submission?', confirm: 'Reject', sharedLabel: 'Why is it rejected? (required, the submitter sees it)' },
}

/** Approve / request changes / reject. Buttons the server says no to stay visible but disabled,
 * with the server's reason next to them. */
export default function DecisionBar({ actions, busy = false, onDecide }: Props) {
  const [open, setOpen] = useState<SubmissionDecision | null>(null)
  const [shared, setShared] = useState('')
  const [internal, setInternal] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const sharedId = useId()
  const internalId = useId()
  const reasonId = useId()

  const reasons = [...new Set((Object.keys(COPY) as SubmissionDecision[]).map((d) => actions[d].reason).filter(Boolean))]

  function start(decision: SubmissionDecision) {
    setOpen(decision)
    setShared('')
    setInternal('')
    setError(null)
  }

  async function confirm() {
    if (!open) return
    setSaving(true)
    setError(null)
    try {
      await onDecide(open, { shared: shared.trim(), internal: internal.trim() })
      setOpen(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not save the decision. Try again.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className={styles.bar} aria-label="Decision">
      <div className={styles.buttons}>
        {(Object.keys(COPY) as SubmissionDecision[]).map((d) => (
          <button
            key={d}
            type="button"
            className={d === 'approve' ? styles.approve : d === 'reject' ? styles.reject : styles.secondary}
            disabled={!actions[d].allowed || busy}
            aria-describedby={actions[d].allowed ? undefined : reasonId}
            onClick={() => start(d)}
          >
            {COPY[d].button}
          </button>
        ))}
      </div>
      {reasons.length > 0 && (
        <p id={reasonId} className={styles.reason}>
          {reasons.join(' ')}
        </p>
      )}

      <Dialog.Root open={open !== null} onOpenChange={(next) => !saving && !next && setOpen(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className={styles.overlay} />
          <Dialog.Content className={styles.dialog}>
            {open && (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  void confirm()
                }}
              >
                <Dialog.Title className={styles.title}>{COPY[open].title}</Dialog.Title>
                <Dialog.Description className={styles.description}>
                  The submitter sees the shared note. The internal note is for compliance only.
                </Dialog.Description>
                <label htmlFor={sharedId} className={styles.label}>
                  {COPY[open].sharedLabel}
                </label>
                <textarea id={sharedId} value={shared} onChange={(e) => setShared(e.target.value)} rows={3} autoFocus />
                <label htmlFor={internalId} className={styles.label}>
                  Internal note (optional)
                </label>
                <textarea id={internalId} value={internal} onChange={(e) => setInternal(e.target.value)} rows={2} />
                {error && (
                  <p className={styles.error} role="alert">
                    {error}
                  </p>
                )}
                <div className={styles.dialogButtons}>
                  <Dialog.Close className={styles.secondary} type="button" disabled={saving}>
                    Cancel
                  </Dialog.Close>
                  <button type="submit" className={open === 'reject' ? styles.reject : styles.approve} disabled={saving || busy}>
                    {saving ? 'Saving…' : COPY[open].confirm}
                  </button>
                </div>
              </form>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </section>
  )
}
