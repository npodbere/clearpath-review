import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { decideFlag, decideSubmission, getSubmission } from '../api/submissions'
import type { Flag, FlagDecision, SubmissionDecision, SubmissionDetail } from '../api/types'
import CopyView from '../components/CopyView'
import DecisionBar from '../components/DecisionBar'
import FlagCard from '../components/FlagCard'
import History from '../components/History'
import StatusBadge from '../components/StatusBadge'
import { numbered } from '../review/highlights'
import { CHANNEL, formatDate, PRODUCT } from '../review/labels'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/SubmissionPage.module.scss'

type Load =
  | { status: 'loading' }
  | { status: 'ready'; detail: SubmissionDetail }
  | { status: 'error'; message: string; notFound: boolean }

/** One submission: the copy with its highlights, the flags, the decision and the history.
 * Reviewers act here; submitters see the same page read-only. */
export default function SubmissionPage() {
  const { id } = useParams()
  const submissionId = Number(id)
  const validId = Number.isInteger(submissionId) && submissionId > 0
  const { session } = useSession()
  const justSubmitted = (useLocation().state as { justSubmitted?: boolean } | null)?.justSubmitted === true
  const [load, setLoad] = useState<Load>(validId ? { status: 'loading' } : { status: 'error', message: 'Submission not found.', notFound: true })
  const [reloads, setReloads] = useState(0)
  const [selected, setSelected] = useState<number | null>(null)
  const [stale, setStale] = useState<string | null>(null)
  const [pendingFlag, setPendingFlag] = useState<number | null>(null)
  const [flagErrors, setFlagErrors] = useState<Record<number, string>>({})

  useEffect(() => {
    if (!validId) return
    const controller = new AbortController()
    getSubmission(submissionId, controller.signal)
      .then((detail) => {
        setLoad({ status: 'ready', detail })
        setStale(null)
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const notFound = error instanceof ApiError && error.status === 404
        setLoad({
          status: 'error',
          notFound,
          message: notFound
            ? "Submission not found, or it isn't visible in the role you're using."
            : error instanceof ApiError
              ? error.message
              : 'Could not load the submission.',
        })
      })
    return () => controller.abort()
  }, [submissionId, validId, reloads])

  function reload() {
    setLoad({ status: 'loading' })
    setFlagErrors({})
    setReloads((n) => n + 1)
  }

  if (load.status === 'loading') return <p className={styles.muted}>Loading submission…</p>
  if (load.status === 'error') {
    return (
      <div className={styles.problem} role="alert">
        <p>{load.message}</p>
        <div className={styles.problemActions}>
          {!load.notFound && (
            <button type="button" className={styles.secondary} onClick={reload}>
              Try again
            </button>
          )}
          <Link to="/submissions">Back to all submissions</Link>
        </div>
      </div>
    )
  }

  const detail = load.detail
  const version = detail.current_version.version_no
  const numbers = numbered(detail.flags)
  const openCount = detail.flags.filter((f) => f.status === 'open').length
  const isReviewer = session?.actingAs.role === 'reviewer'

  /** One flag save at a time (the cards wait while one is saving), so an older response can
   * never replace a newer one. Resolves true when saved. */
  async function onFlag(flag: Flag, decision: FlagDecision, reason?: string): Promise<boolean> {
    if (pendingFlag !== null) return false
    setPendingFlag(flag.id)
    setFlagErrors((all) => {
      const rest = { ...all }
      delete rest[flag.id]
      return rest
    })
    try {
      setLoad({ status: 'ready', detail: await decideFlag(flag.id, decision, version, reason) })
      return true
    } catch (error) {
      if (error instanceof ApiError && error.code === 'stale_version') setStale(error.message)
      else setFlagErrors((all) => ({ ...all, [flag.id]: error instanceof ApiError ? error.message : 'Could not save. Try again.' }))
      return false
    } finally {
      setPendingFlag(null)
    }
  }

  async function onDecide(decision: SubmissionDecision, notes: { shared: string; internal: string }) {
    try {
      setLoad({ status: 'ready', detail: await decideSubmission(detail.id, decision, version, notes) })
    } catch (error) {
      if (error instanceof ApiError && error.code === 'stale_version') setStale(error.message)
      throw error // the dialog shows the reason
    }
  }

  return (
    <div className={styles.page}>
      <Link to="/submissions" className={styles.back}>
        ← All submissions
      </Link>
      <header className={styles.header}>
        <h1 className={styles.title}>{detail.title}</h1>
        <StatusBadge status={detail.status} />
      </header>
      <p className={styles.meta}>
        {PRODUCT[detail.product]} · {CHANNEL[detail.channel]} · Launches {formatDate(detail.launch_date)}
        {detail.overdue && <span className={styles.overdue}>Overdue</span>} · v{version} by {detail.current_version.created_by.name}
        {detail.affiliate && ` · ${detail.affiliate.name}`}
      </p>

      {justSubmitted && (
        <p className={styles.submitted} role="status">
          Submitted for review.{' '}
          {detail.flags.length > 0
            ? `The pre-check found ${detail.flags.length} possible issue${detail.flags.length === 1 ? '' : 's'}, listed below.`
            : 'The pre-check found nothing; a reviewer will still look at it.'}
        </p>
      )}

      {stale && (
        <div className={styles.stale} role="alert">
          <span>{stale}</span>
          <button type="button" className={styles.secondary} onClick={reload}>
            Reload
          </button>
        </div>
      )}

      <div className={styles.columns}>
        <section aria-labelledby="copy-heading">
          <h2 id="copy-heading" className={styles.heading}>
            Copy · v{version}
          </h2>
          <CopyView copy={detail.current_version.copy_text} flags={detail.flags} numbers={numbers} selected={selected} onSelect={setSelected} />
        </section>

        <section aria-labelledby="flags-heading">
          <h2 id="flags-heading" className={styles.heading}>
            Flags · {openCount} open of {detail.flags.length}
          </h2>
          {!isReviewer && detail.flags.length > 0 && (
            <p className={styles.muted}>Found by the automatic pre-check. A reviewer confirms or dismisses each one.</p>
          )}
          {detail.flags.length === 0 ? (
            <p className={styles.empty}>The pre-check found nothing. A person still reviews and approves it.</p>
          ) : (
            <ol className={styles.flags}>
              {detail.flags.map((flag) => (
                <li key={flag.id}>
                  <FlagCard
                    flag={flag}
                    number={numbers.get(flag.id)!}
                    selected={selected === flag.id}
                    canDecide={detail.allowed_actions.decide_flags.allowed}
                    pending={pendingFlag === flag.id}
                    busy={pendingFlag !== null}
                    error={flagErrors[flag.id] ?? null}
                    onSelect={() => setSelected(flag.id)}
                    onDecide={(decision, reason) => onFlag(flag, decision, reason)}
                  />
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>

      {/* Shown to reviewers only (submitters would see three disabled buttons); what's allowed
          still comes from the server. Decisions wait while a flag is saving. */}
      {isReviewer && <DecisionBar actions={detail.allowed_actions} busy={pendingFlag !== null} onDecide={onDecide} />}

      <section aria-labelledby="history-heading">
        <h2 id="history-heading" className={styles.heading}>
          History
        </h2>
        <History events={detail.history} />
      </section>
    </div>
  )
}
