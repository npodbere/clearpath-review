import * as AlertDialog from '@radix-ui/react-alert-dialog'
import { useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'
import styles from '../scss/components/ResetDemoButton.module.scss'

/** A demo control, not a product feature: restores the sample data for everyone. */
export default function ResetDemoButton() {
  const [open, setOpen] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Counts successful resets, so each one restarts the message's timer (even back to back).
  const [resets, setResets] = useState(0)
  const [done, setDone] = useState(false)

  useEffect(() => {
    if (resets === 0) return
    const timer = setTimeout(() => setDone(false), 4000)
    return () => clearTimeout(timer)
  }, [resets])

  async function reset() {
    setResetting(true)
    setError(null)
    try {
      await api<{ ok: boolean }>('/api/demo/reset', { method: 'POST' })
      setOpen(false)
      setDone(true)
      setResets((n) => n + 1)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not reset the demo data. Try again.')
    } finally {
      setResetting(false)
    }
  }

  function onOpenChange(next: boolean) {
    if (resetting) return // keep the dialog open until the reset finishes
    setOpen(next)
    if (next) setError(null)
  }

  return (
    <>
      <span className={styles.status} role="status">
        {done ? 'Demo data restored.' : ''}
      </span>
      <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
        <AlertDialog.Trigger className={styles.trigger}>Reset demo</AlertDialog.Trigger>
        <AlertDialog.Portal>
          <AlertDialog.Overlay className={styles.overlay} />
          <AlertDialog.Content className={styles.dialog}>
            <AlertDialog.Title className={styles.title}>Reset the demo data?</AlertDialog.Title>
            <AlertDialog.Description className={styles.description}>
              This restores the sample submissions, flags and history. Changes anyone made in the demo are
              lost. You stay signed in.
            </AlertDialog.Description>
            {error && (
              <p className={styles.error} role="alert">
                {error}
              </p>
            )}
            <div className={styles.buttons}>
              <AlertDialog.Cancel className={styles.cancel} disabled={resetting}>
                Cancel
              </AlertDialog.Cancel>
              <button type="button" className={styles.confirm} onClick={reset} disabled={resetting}>
                {resetting ? 'Resetting…' : 'Reset demo data'}
              </button>
            </div>
          </AlertDialog.Content>
        </AlertDialog.Portal>
      </AlertDialog.Root>
    </>
  )
}
