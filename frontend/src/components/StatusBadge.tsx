import type { SubmissionStatus } from '../api/types'
import { STATUS } from '../review/labels'
import styles from '../scss/components/StatusBadge.module.scss'

/** Status as text, with color only as a second signal. */
export default function StatusBadge({ status }: { status: SubmissionStatus }) {
  return <span className={`${styles.badge} ${styles[status]}`}>{STATUS[status]}</span>
}
