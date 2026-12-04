import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError } from '../api/client'
import { countSubmissions, listAffiliates, listSubmissions, queryString } from '../api/submissions'
import type { Membership, QueueFilters, Ref, SubmissionSummary, Tab, TabCounts } from '../api/types'
import StatusBadge from '../components/StatusBadge'
import { apiFilters, DUE, parseFilters, plainStatus, tabsFor } from '../review/filters'
import { CHANNEL, formatDate, PRODUCT } from '../review/labels'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/QueuePage.module.scss'

function heading(m: Membership): string {
  if (m.role === 'reviewer') return 'Review queue'
  if (m.role === 'marketer') return 'My submissions'
  return `${m.affiliate?.name ?? 'Partner'} submissions`
}

/** Results remember which query they answer, so "loading" is simply "not for this query yet". */
type Loaded<T> = { key: string; value: T } | { key: string; error: string }

/** The queue for reviewers and the submission list for marketers and affiliates: one page, worded
 * for the role. Every filter lives in the URL, so back, refresh and shared links all work. */
export default function QueuePage() {
  const { session } = useSession()
  const [params, setParams] = useSearchParams()
  const [counts, setCounts] = useState<Loaded<TabCounts> | null>(null)
  const [rows, setRows] = useState<Loaded<SubmissionSummary[]> | null>(null)
  const [reloads, setReloads] = useState(0)
  const [partners, setPartners] = useState<Ref[]>([])
  const [partnersFailed, setPartnersFailed] = useState(false)
  const [partnerReloads, setPartnerReloads] = useState(0)
  const tabRefs = useRef(new Map<Tab, HTMLButtonElement>())

  const membership = session!.actingAs
  const isReviewer = membership.role === 'reviewer'
  const url = parseFilters(params)
  const affiliateId = isReviewer ? url.affiliate_id : undefined
  // The filters other than the tab, stable while they're the same (switching tabs keeps the
  // counts), so it only refetches when they change.
  const withoutTab = new URLSearchParams(params)
  withoutTab.delete('tab')
  const filterSearch = withoutTab.toString()
  const base: Omit<QueueFilters, 'tab'> = useMemo(
    () => apiFilters(membership.role, parseFilters(new URLSearchParams(filterSearch))),
    [membership.role, filterSearch],
  )
  const countsKey = `${queryString(base)}#${reloads}`
  const tabs = tabsFor(membership.role)
  const countsNow = counts?.key === countsKey ? counts : null
  const loadedCounts = countsNow && 'value' in countsNow ? countsNow.value : null
  const countsError = countsNow && 'error' in countsNow ? countsNow.error : null
  // Reviewers start on "Needs review". Submitters start on the first tab with anything in it
  // (or the first tab, if the counts can't be loaded).
  const tab: Tab | null =
    url.tab ??
    (isReviewer
      ? 'needs_review'
      : loadedCounts
        ? (tabs.find((t) => loadedCounts[t.tab] > 0) ?? tabs[0]).tab
        : countsError
          ? tabs[0].tab
          : null)
  const rowsKey = `${queryString({ ...base, tab: tab ?? undefined })}#${reloads}`

  useEffect(() => {
    const controller = new AbortController()
    countSubmissions(base, controller.signal)
      .then((value) => setCounts({ key: countsKey, value }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setCounts({ key: countsKey, error: e instanceof ApiError ? e.message : 'Could not load counts.' })
      })
    return () => controller.abort()
  }, [base, countsKey])

  useEffect(() => {
    if (tab === null) return
    const controller = new AbortController()
    listSubmissions({ ...base, tab }, controller.signal)
      .then((value) => setRows({ key: rowsKey, value }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setRows({ key: rowsKey, error: e instanceof ApiError ? e.message : 'Could not load submissions.' })
      })
    return () => controller.abort()
  }, [base, rowsKey, tab])

  // The partner filter offers the partners this role may see, whatever is on screen.
  useEffect(() => {
    if (!isReviewer) return
    const controller = new AbortController()
    listAffiliates(controller.signal)
      .then((list) => {
        setPartners(list)
        setPartnersFailed(false)
      })
      .catch(() => {
        // The list itself still works; the filter says it couldn't load its options.
        if (!controller.signal.aborted) setPartnersFailed(true)
      })
    return () => controller.abort()
  }, [isReviewer, partnerReloads])

  /** Tabs: arrow keys, Home and End move between them (and show that tab). */
  function onTabKey(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = tabs.length - 1
    const moves: Record<string, number> = { ArrowRight: index === last ? 0 : index + 1, ArrowLeft: index === 0 ? last : index - 1, Home: 0, End: last }
    const next: number | undefined = moves[e.key]
    if (next === undefined) return
    e.preventDefault()
    const target = tabs[next].tab
    tabRefs.current.get(target)?.focus()
    setFilter('tab', target)
  }

  function setFilter(name: string, value: string | undefined) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    setParams(next)
  }

  const current = rows?.key === rowsKey ? rows : null
  const list = current && 'value' in current ? current.value : null
  // Only filters that are actually sent (the partner filter is for reviewers).
  const filtered = Boolean(url.due || url.product || url.channel || affiliateId || base.updated)

  return (
    <section>
      <div className={styles.header}>
        <h1 className={styles.title}>{heading(membership)}</h1>
        {!isReviewer && (
          <Link to="/submissions/new" className={styles.primary}>
            New submission
          </Link>
        )}
      </div>

      <div className={styles.tabs} role="tablist" aria-label="Status">
        {tabs.map(({ tab: t, label }, index) => (
          <button
            key={t}
            ref={(el) => {
              if (el) tabRefs.current.set(t, el)
              else tabRefs.current.delete(t)
            }}
            id={`queue-tab-${t}`}
            type="button"
            role="tab"
            className={styles.tab}
            aria-selected={t === tab}
            aria-controls="queue-panel"
            tabIndex={t === tab || (tab === null && index === 0) ? 0 : -1}
            onClick={() => setFilter('tab', t)}
            onKeyDown={(e) => onTabKey(e, index)}
          >
            {label}
            {loadedCounts && <span className={styles.count}>{loadedCounts[t]}</span>}
          </button>
        ))}
      </div>
      {countsError && (
        <div className={styles.error} role="alert">
          <p>Couldn't load the counts: {countsError}</p>
          <button type="button" className={styles.retry} onClick={() => setReloads((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}

      <div className={styles.filters} role="group" aria-label="Filters">
        <label>
          Launch
          <select value={url.due ?? ''} onChange={(e) => setFilter('due', e.target.value)}>
            <option value="">Any time</option>
            {Object.entries(DUE).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Product
          <select value={url.product ?? ''} onChange={(e) => setFilter('product', e.target.value)}>
            <option value="">Any product</option>
            {Object.entries(PRODUCT).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Channel
          <select value={url.channel ?? ''} onChange={(e) => setFilter('channel', e.target.value)}>
            <option value="">Any channel</option>
            {Object.entries(CHANNEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {isReviewer && (
          <label>
            Partner
            <select value={url.affiliate_id ?? ''} onChange={(e) => setFilter('affiliate_id', e.target.value)}>
              <option value="">Any partner</option>
              {partners.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
              {/* Keep a selected partner visible even before (or without) the list of names. */}
              {url.affiliate_id && !partners.some((p) => p.id === url.affiliate_id) && (
                <option value={url.affiliate_id}>Partner #{url.affiliate_id}</option>
              )}
            </select>
          </label>
        )}
        {isReviewer && partnersFailed && (
          <span className={styles.inlineError} role="alert">
            Couldn't load partners.{' '}
            <button type="button" className={styles.link} onClick={() => setPartnerReloads((n) => n + 1)}>
              Try again
            </button>
          </span>
        )}
        {isReviewer && (
          <label className={styles.check}>
            <input type="checkbox" checked={url.updated} onChange={(e) => setFilter('updated', e.target.checked ? '1' : undefined)} />
            Updated since you reviewed
          </label>
        )}
        {membership.role === 'marketer' && (
          <label className={styles.check}>
            <input type="checkbox" checked={url.all} onChange={(e) => setFilter('all', e.target.checked ? '1' : undefined)} />
            Include other marketers' work
          </label>
        )}
        {filtered && (
          <button
            type="button"
            className={styles.link}
            onClick={() => setParams(new URLSearchParams(url.tab ? { tab: url.tab } : {}))}
          >
            Clear filters
          </button>
        )}
      </div>

      <div id="queue-panel" role="tabpanel" aria-labelledby={tab ? `queue-tab-${tab}` : undefined}>
        {current === null && <p className={styles.muted}>Loading submissions…</p>}
        {current && 'error' in current && (
          <div className={styles.error} role="alert">
            <p>{current.error}</p>
            <button type="button" className={styles.retry} onClick={() => setReloads((n) => n + 1)}>
              Try again
            </button>
          </div>
        )}
        {list && list.length === 0 && (
          <p className={styles.empty}>
            {filtered ? 'Nothing matches these filters.' : 'Nothing here right now.'}
            {!isReviewer && tab === 'waiting' && !filtered && ' When a reviewer asks for changes, it shows up here.'}
          </p>
        )}
        {/* On a narrow screen the table scrolls inside its box, not the whole page; the box is
            focusable so keyboard users can scroll it too. */}
        {list && list.length > 0 && (
          <div className={styles.tableScroll} tabIndex={0} role="region" aria-label="Submissions list">
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Submission</th>
                  <th scope="col">Status</th>
                  {isReviewer && <th scope="col">Open flags</th>}
                  <th scope="col">Launch</th>
                  <th scope="col">{isReviewer ? 'Submitted by' : 'Product'}</th>
                </tr>
              </thead>
              <tbody>
                {list.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <Link to={`/submissions/${s.id}`}>{s.title}</Link>
                      {isReviewer && s.yours && <span className={styles.yours}>Your submission</span>}
                      {isReviewer && s.updated_since_you_reviewed && <span className={styles.updated}>Updated since you reviewed</span>}
                    </td>
                    <td>{isReviewer ? <StatusBadge status={s.status} /> : plainStatus(s)}</td>
                    {isReviewer && <td>{s.open_flags === 0 ? 'None' : `${s.open_flags} of ${s.total_flags}`}</td>}
                    <td>
                      {formatDate(s.launch_date)}
                      {s.overdue && <span className={styles.overdue}>Overdue</span>}
                    </td>
                    <td>
                      {isReviewer ? (
                        <>
                          {s.submitted_by.name}
                          {s.affiliate && <span className={styles.muted}> · {s.affiliate.name}</span>}
                        </>
                      ) : (
                        `${PRODUCT[s.product]} · ${CHANNEL[s.channel]}`
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}
