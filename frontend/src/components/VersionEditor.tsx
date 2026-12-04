import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import styles from '../scss/components/VersionEditor.module.scss'

const MAX_COPY = 10_000

type Props = {
  /** The draft; the page keeps it, so it survives a reload of the submission. */
  copy: string
  onChange: (copy: string) => void
  /** The current version's copy, to tell whether anything changed. */
  currentCopy: string
  /** Why saving isn't possible right now (the draft is kept); null when it is. */
  blocked?: string | null
  submitLabel: string
  /** Saves a new version; rejects with ApiError when the server refuses. */
  onSave: (copy: string) => Promise<void>
  onCancel: () => void
}

/** Edit the copy and save it as a new version. The pre-check runs again on save. */
export default function VersionEditor({ copy, onChange, currentCopy, blocked = null, submitLabel, onSave, onCancel }: Props) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const id = useId()
  const length = Array.from(copy).length
  const unchanged = copy === currentCopy

  async function save(e: FormEvent) {
    e.preventDefault()
    if (blocked) return
    if (!copy.trim()) {
      setError('Add the marketing copy to review.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await onSave(copy)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save. Try again.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className={styles.editor} onSubmit={save}>
      <label htmlFor={id} className={styles.label}>
        Edit the copy (saved as a new version; the pre-check runs again)
      </label>
      <textarea
        id={id}
        rows={8}
        value={copy}
        disabled={saving}
        onChange={(e) => {
          onChange(e.target.value)
          setError(null)
        }}
        aria-invalid={Boolean(error)}
        aria-describedby={[error ? `${id}-error` : `${id}-count`, blocked ? `${id}-blocked` : ''].join(' ').trim()}
        autoFocus
      />
      <p id={`${id}-count`} className={length > MAX_COPY ? styles.over : styles.count}>
        {length.toLocaleString()} / {MAX_COPY.toLocaleString()} characters
      </p>
      {error && (
        <p id={`${id}-error`} className={styles.error} role="alert">
          {error}
        </p>
      )}
      {blocked && (
        <p id={`${id}-blocked`} className={styles.blocked}>
          {blocked}
        </p>
      )}
      <div className={styles.actions}>
        <button type="submit" className={styles.primary} disabled={saving || unchanged || length > MAX_COPY || Boolean(blocked)}>
          {saving ? 'Saving…' : submitLabel}
        </button>
        <button type="button" className={styles.secondary} disabled={saving} onClick={onCancel}>
          Cancel
        </button>
        {unchanged && <span className={styles.hint}>Make a change to save a new version.</span>}
      </div>
    </form>
  )
}
