import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { ApiError } from '../api/client'
import { createSubmission } from '../api/submissions'
import type { Channel, NewSubmission, Product } from '../api/types'
import { CHANNEL, PRODUCT } from '../review/labels'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/NewSubmissionPage.module.scss'

const MAX_COPY = 10_000
const MAX_TITLE = 200
const NEW_SUFFIX = ' (new)'
type Field = 'title' | 'product' | 'channel' | 'launch_date' | 'copy_text'
const FIELD_ORDER: Field[] = ['title', 'product', 'channel', 'launch_date', 'copy_text']
// Server codes that belong to one field.
const CODE_FIELD: Record<string, Field> = { title_blank: 'title', copy_blank: 'copy_text', launch_date_past: 'launch_date' }

function todayLocal(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** Submit copy for review. The server runs the pre-check and saves version 1; on success we open
 * the new submission, where its flags already show, so it can be fixed before review. */
export default function NewSubmissionPage() {
  const { session } = useSession()
  const navigate = useNavigate()
  // "Start a new submission from this copy" (after a rejection) passes the original along.
  const from = (useLocation().state as { from?: { id: number; title: string; product: Product; channel: Channel; copy: string } } | null)?.from
  const ids = { title: useId(), product: useId(), channel: useId(), launch: useId(), copy: useId() }
  const [form, setForm] = useState<{ title: string; product: Product | ''; channel: Channel | ''; launch_date: string; copy_text: string }>({
    // Shorten the old title if needed so the prefill stays within the limit.
    title: from ? Array.from(from.title).slice(0, MAX_TITLE - NEW_SUFFIX.length).join('') + NEW_SUFFIX : '',
    product: from?.product ?? '',
    channel: from?.channel ?? '',
    launch_date: '',
    copy_text: from?.copy ?? '',
  })
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  // After a failed submit, the first invalid field gets focus (its error is read with it), once
  // the fields are enabled again.
  const focusNext = useRef<Field | null>(null)
  const fieldIds: Record<Field, string> = { title: ids.title, product: ids.product, channel: ids.channel, launch_date: ids.launch, copy_text: ids.copy }

  useEffect(() => {
    if (saving || !focusNext.current) return
    document.getElementById(fieldIds[focusNext.current])?.focus()
    focusNext.current = null
  })

  const membership = session!.actingAs
  if (membership.role === 'reviewer') {
    return (
      <p className={styles.notice}>
        Reviewers don't submit marketing. Switch to a marketer or affiliate role to submit. <Link to="/submissions">Back to the queue</Link>
      </p>
    )
  }

  const copyLength = Array.from(form.copy_text).length

  function check(): Partial<Record<Field, string>> {
    const found: Partial<Record<Field, string>> = {}
    if (!form.title.trim()) found.title = 'Add a title.'
    if (!form.product) found.product = 'Choose a product.'
    if (!form.channel) found.channel = 'Choose a channel.'
    if (!form.launch_date) found.launch_date = 'Choose a launch date.'
    if (!form.copy_text.trim()) found.copy_text = 'Add the marketing copy to review.'
    else if (copyLength > MAX_COPY) found.copy_text = `Keep it under ${MAX_COPY.toLocaleString()} characters.`
    return found
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    const found = check()
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length > 0) {
      focusNext.current = FIELD_ORDER.find((f) => found[f]) ?? null
      return
    }
    setSaving(true)
    try {
      const body: NewSubmission = { ...(form as NewSubmission), ...(from ? { based_on_submission_id: from.id } : {}) }
      const created = await createSubmission(body)
      navigate(`/submissions/${created.id}`, { state: { justSubmitted: true } })
    } catch (error) {
      if (error instanceof ApiError) {
        const byField: Partial<Record<Field, string>> = {}
        for (const f of error.fields) if (f.field in form) byField[f.field as Field] = f.message
        if (CODE_FIELD[error.code]) byField[CODE_FIELD[error.code]] = error.message
        setErrors(byField)
        focusNext.current = FIELD_ORDER.find((f) => byField[f]) ?? null
        if (Object.keys(byField).length === 0) setFormError(error.message) // announced by its role="alert"
      } else {
        setFormError('Could not submit. Try again.')
      }
    } finally {
      setSaving(false)
    }
  }

  function update<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((f) => ({ ...f, [key]: value }))
    // Editing a field clears its own error (others stay until they're fixed or resubmitted).
    setErrors((all) => {
      const rest = { ...all }
      delete rest[key as Field]
      return rest
    })
    setFormError(null)
  }

  function fieldError(field: Field, id: string) {
    return errors[field] ? (
      <p id={`${id}-error`} className={styles.fieldError}>
        {errors[field]}
      </p>
    ) : null
  }

  const describedBy = (field: Field, id: string) => (errors[field] ? `${id}-error` : undefined)

  return (
    <section className={styles.page}>
      <Link to="/submissions" className={styles.back}>
        ← All submissions
      </Link>
      <h1 className={styles.title}>New submission</h1>
      {from && (
        <p className={styles.from} role="status">
          Starting from the rejected “{from.title}”. Fix what the reviewer flagged before submitting; the two stay linked.
        </p>
      )}
      <p className={styles.lead}>
        {membership.affiliate ? `Submitting for ${membership.affiliate.name}. ` : ''}
        The automatic pre-check runs as soon as you submit, so you can fix what it finds before a reviewer looks.
      </p>

      <form className={styles.form} onSubmit={submit} noValidate>
        <label htmlFor={ids.title}>Title</label>
        <input
          id={ids.title}
          value={form.title}
          maxLength={MAX_TITLE}
          required
          disabled={saving}
          onChange={(e) => update('title', e.target.value)}
          aria-invalid={Boolean(errors.title)}
          aria-describedby={describedBy('title', ids.title)}
        />
        {fieldError('title', ids.title)}

        <div className={styles.row}>
          <div>
            <label htmlFor={ids.product}>Product</label>
            <select
              id={ids.product}
              value={form.product}
              required
              disabled={saving}
              onChange={(e) => update('product', e.target.value as Product)}
              aria-invalid={Boolean(errors.product)}
              aria-describedby={describedBy('product', ids.product)}
            >
              <option value="">Choose…</option>
              {Object.entries(PRODUCT).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            {fieldError('product', ids.product)}
          </div>
          <div>
            <label htmlFor={ids.channel}>Channel</label>
            <select
              id={ids.channel}
              value={form.channel}
              required
              disabled={saving}
              onChange={(e) => update('channel', e.target.value as Channel)}
              aria-invalid={Boolean(errors.channel)}
              aria-describedby={describedBy('channel', ids.channel)}
            >
              <option value="">Choose…</option>
              {Object.entries(CHANNEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            {fieldError('channel', ids.channel)}
          </div>
          <div>
            <label htmlFor={ids.launch}>Launch date</label>
            <input
              id={ids.launch}
              type="date"
              min={todayLocal()}
              value={form.launch_date}
              required
              disabled={saving}
              onChange={(e) => update('launch_date', e.target.value)}
              aria-invalid={Boolean(errors.launch_date)}
              aria-describedby={describedBy('launch_date', ids.launch)}
            />
            {fieldError('launch_date', ids.launch)}
          </div>
        </div>

        <label htmlFor={ids.copy}>Marketing copy</label>
        <textarea
          id={ids.copy}
          rows={10}
          required
          disabled={saving}
          value={form.copy_text}
          onChange={(e) => update('copy_text', e.target.value)}
          aria-invalid={Boolean(errors.copy_text)}
          aria-describedby={[describedBy('copy_text', ids.copy), `${ids.copy}-count`].filter(Boolean).join(' ')}
        />
        <p id={`${ids.copy}-count`} className={copyLength > MAX_COPY ? styles.over : styles.count}>
          {copyLength.toLocaleString()} / {MAX_COPY.toLocaleString()} characters
        </p>
        {fieldError('copy_text', ids.copy)}

        {formError && (
          <p className={styles.formError} role="alert">
            {formError}
          </p>
        )}
        <div className={styles.actions}>
          <button type="submit" className={styles.primary} disabled={saving}>
            {saving ? 'Submitting…' : 'Submit for review'}
          </button>
          <Link to="/submissions">Cancel</Link>
        </div>
      </form>
    </section>
  )
}
