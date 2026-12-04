import { Link } from 'react-router'
import type { Membership, TabCounts } from '../api/types'
import CountCard, { type CountCardSpec } from '../components/CountCard'
import RecurringIssuesCard from '../components/RecurringIssuesCard'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/HomePage.module.scss'

const inProgress = (c: TabCounts) => c.needs_review + c.waiting
// Due-date cards count both tabs; each part links to its own tab, so every link's list matches.
const REVIEWER_PARTS: CountCardSpec['parts'] = [
  { tab: 'needs_review', label: (n) => `${n} to review` },
  { tab: 'waiting', label: (n) => `${n} waiting on changes` },
]
const SUBMITTER_PARTS: CountCardSpec['parts'] = [
  { tab: 'waiting', label: (n) => `${n} need${n === 1 ? 's' : ''} your changes` },
  { tab: 'needs_review', label: (n) => `${n} in review` },
]

/** Reviewers: what's late or about to launch, what changed since they looked, what's waiting. */
const REVIEWER_CARDS: CountCardSpec[] = [
  {
    title: 'Overdue',
    params: { due: 'overdue' },
    value: inProgress,
    parts: REVIEWER_PARTS,
    warning: true,
  },
  {
    title: 'Launching in 3 days, not approved',
    params: { due: 'next_3_days' },
    value: inProgress,
    parts: REVIEWER_PARTS,
    warning: true,
  },
  { title: 'Updated since you reviewed', params: { tab: 'needs_review', updated: '1' }, value: (c) => c.needs_review },
  { title: 'To review', params: { tab: 'needs_review' }, value: (c) => c.needs_review },
]

/** Marketers and partners: what's waiting on them, and what's in review. */
const SUBMITTER_CARDS: CountCardSpec[] = [
  { title: 'Needs your changes', params: { tab: 'waiting' }, value: (c) => c.waiting, warning: true },
  { title: 'In review', params: { tab: 'needs_review' }, value: (c) => c.needs_review },
  {
    title: 'Launching in 3 days, not approved',
    params: { due: 'next_3_days' },
    value: inProgress,
    parts: SUBMITTER_PARTS,
    warning: true,
  },
]

function heading(m: Membership): string {
  if (m.role === 'reviewer') return 'Your review work'
  if (m.role === 'marketer') return 'Your submissions'
  return `${m.affiliate?.name ?? 'Partner'} submissions`
}

/** Home: one card per "what needs me now?", each opening the matching list. */
export default function HomePage() {
  const { session } = useSession()
  const membership = session!.actingAs
  const isReviewer = membership.role === 'reviewer'
  const cards = isReviewer ? REVIEWER_CARDS : SUBMITTER_CARDS

  return (
    <section>
      <header className={styles.header}>
        <div>
          <h1 className={styles.title}>{heading(membership)}</h1>
          <p className={styles.lead}>What needs you now. Each number opens the matching list.</p>
        </div>
        {!isReviewer && (
          <Link to="/submissions/new" className={styles.primary}>
            Submit new copy
          </Link>
        )}
      </header>
      <div className={styles.grid}>
        {cards.map((spec) => (
          <CountCard key={spec.title} spec={spec} role={membership.role} />
        ))}
        {isReviewer && <RecurringIssuesCard />}
      </div>
      <p className={styles.all}>
        <Link to="/submissions">All submissions →</Link>
      </p>
    </section>
  )
}
