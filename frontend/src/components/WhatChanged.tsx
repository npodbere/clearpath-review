import { useId } from 'react'
import { diffWords } from '../review/diff'
import styles from '../scss/components/WhatChanged.module.scss'

type Props = { fromVersion: number; toVersion: number; before: string; after: string; heading: string }

/** Word-level changes between two versions. Added and removed text use <ins>/<del>, a color,
 * and a text label read by screen readers, so the change never depends on color alone. */
export default function WhatChanged({ fromVersion, toVersion, before, after, heading }: Props) {
  const headingId = useId()
  const parts = diffWords(before, after)
  const added = parts.filter((p) => p.kind === 'added').length
  const removed = parts.filter((p) => p.kind === 'removed').length
  return (
    <section className={styles.panel} aria-labelledby={headingId}>
      <h2 id={headingId} className={styles.heading}>
        {heading} · v{fromVersion} → v{toVersion}
      </h2>
      <p className={styles.summary}>
        {added} addition{added === 1 ? '' : 's'}, {removed} removal{removed === 1 ? '' : 's'}.{' '}
        <span className={styles.legend}>
          <ins>Added</ins> <del>removed</del>
        </span>
      </p>
      <div className={styles.text}>
        {parts.map((p, i) =>
          p.kind === 'same' ? (
            <span key={i}>{p.text}</span>
          ) : p.kind === 'added' ? (
            <ins key={i}>
              <span className={styles.srOnly}>[added: </span>
              {p.text}
              <span className={styles.srOnly}>]</span>
            </ins>
          ) : (
            <del key={i}>
              <span className={styles.srOnly}>[removed: </span>
              {p.text}
              <span className={styles.srOnly}>]</span>
            </del>
          ),
        )}
      </div>
    </section>
  )
}
