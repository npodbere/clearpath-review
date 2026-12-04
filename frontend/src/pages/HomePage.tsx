import type { Membership } from '../api/types'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/HomePage.module.scss'

function placeholder(m: Membership): { title: string; body: string } {
  switch (m.role) {
    case 'reviewer':
      return {
        title: 'Review queue',
        body: 'Submissions waiting for compliance review will appear here, with the ones launching soonest first.',
      }
    case 'marketer':
      return {
        title: 'My submissions',
        body: 'Your submissions and where each one is in review will appear here.',
      }
    case 'affiliate': {
      const partner = m.affiliate?.name ?? 'Your partner'
      return {
        title: `${partner} submissions`,
        body: `${partner}'s submissions and their review status will appear here. In this role you only see ${partner}'s work.`,
      }
    }
  }
}

/** Placeholder home per role until the real screens land. */
export default function HomePage() {
  const { session } = useSession()
  if (!session) return null
  const { title, body } = placeholder(session.actingAs)
  return (
    <section>
      <h1 className={styles.title}>{title}</h1>
      <p className={styles.empty}>{body}</p>
    </section>
  )
}
