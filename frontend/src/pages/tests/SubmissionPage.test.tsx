import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { SubmissionDetail } from '../../api/types'
import { sessionStore } from '../../session/store'
import { COPY, detail, flag, jsonResponse, maya, sessionFor } from '../../tests/fixtures'
import SubmissionPage from '../SubmissionPage'

const priya = { membership_id: 3, user_id: 3, name: 'Priya Shah', role: 'marketer' as const, affiliate: null, description: '' }

function StateOf() {
  return <p data-testid="state">{JSON.stringify(useLocation().state)}</p>
}

function renderPage(path: string | { pathname: string; state: unknown } = '/submissions/7') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/submissions/:id" element={<SubmissionPage />} />
        <Route path="/submissions" element={<p>Home</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

/** A fake API: GET returns `current`; POSTs return whatever `onPost` answers. */
function stubApi(current: SubmissionDetail, onPost: (url: string, body: Record<string, unknown>) => Response = () => jsonResponse(current)) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return Promise.resolve(onPost(url, JSON.parse(String(init.body))))
    return Promise.resolve(url === '/api/submissions/7' ? jsonResponse(current) : jsonResponse({ detail: 'Submission not found.', code: 'submission_not_found' }, 404))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function posts(fetchMock: ReturnType<typeof stubApi>) {
  return fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url, init]) => [url, JSON.parse(String(init!.body))])
}

describe('SubmissionPage', () => {
  it('shows the copy with numbered highlights and the flags, whole-copy first', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail())
    renderPage()

    const highlight = await screen.findByRole('button', { name: /^5\.99%\. Flag 2: Rate shown without APR \(open\)/ })
    expect(highlight).toBeInTheDocument()
    const cards = screen.getAllByRole('article')
    expect(cards.map((c) => within(c).getByRole('heading').textContent)).toEqual([
      'Missing required disclosure',
      'Rate shown without APR',
      'Urgency without an end date',
    ])
    expect(within(cards[0]).getByText('Applies to the whole copy')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /Flags · 3 open of 3/ })).toBeInTheDocument()
  })

  it('selects a flag from its highlight', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail())
    renderPage()

    const highlight = await screen.findByRole('button', { name: /^Act now\./ })
    await userEvent.click(highlight)
    expect(highlight).toHaveAttribute('aria-pressed', 'true')
  })

  it('accepting saves right away, for the version on screen', async () => {
    sessionStore.signIn(sessionFor(maya))
    const accepted = detail({ flags: detail().flags.map((f) => (f.id === 1 ? { ...f, status: 'accepted', decided_by: { id: 1, name: 'Maya Chen' } } : f)) })
    const fetchMock = stubApi(detail(), () => jsonResponse(accepted))
    renderPage()

    const card = (await screen.findAllByRole('article'))[1]
    await userEvent.click(within(card).getByRole('button', { name: 'Confirm issue' }))

    expect(posts(fetchMock)).toEqual([['/api/flags/1/decision', { decision: 'accept', reason: null, expected_version_no: 1 }]])
    expect(await within(screen.getAllByRole('article')[1]).findByText('Confirmed issue')).toBeInTheDocument()
    expect(within(screen.getAllByRole('article')[1]).getByText(/by Maya Chen/)).toBeInTheDocument()
  })

  it('dismissing needs a reason', async () => {
    sessionStore.signIn(sessionFor(maya))
    const fetchMock = stubApi(detail())
    renderPage()

    const card = (await screen.findAllByRole('article'))[1]
    await userEvent.click(within(card).getByRole('button', { name: 'Not an issue…' }))
    const save = within(card).getByRole('button', { name: 'Mark not an issue' })
    expect(save).toBeDisabled()
    await userEvent.type(within(card).getByLabelText(/Why isn't it an issue/), '  APR is in the footer  ')
    await userEvent.click(save)

    expect(posts(fetchMock)).toEqual([['/api/flags/1/decision', { decision: 'dismiss', reason: 'APR is in the footer', expected_version_no: 1 }]])
  })

  it('keeps the dismissal reason and the form open when saving fails', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail(), () => jsonResponse({ detail: 'Something went wrong (500). Try again.', code: 'error' }, 500))
    renderPage()

    const card = (await screen.findAllByRole('article'))[1]
    await userEvent.click(within(card).getByRole('button', { name: 'Not an issue…' }))
    await userEvent.type(within(card).getByLabelText(/Why isn't it an issue/), 'APR is in the footer')
    await userEvent.click(within(card).getByRole('button', { name: 'Mark not an issue' }))

    expect(await within(card).findByRole('alert')).toHaveTextContent('Something went wrong')
    expect(within(card).getByLabelText(/Why isn't it an issue/)).toHaveValue('APR is in the footer')
  })

  it('selects a flag from its card with the keyboard', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail())
    renderPage()

    const title = await screen.findByRole('button', { name: 'Urgency without an end date' })
    title.focus()
    await userEvent.keyboard('{Enter}')
    expect(title).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: /^Act now\./ })).toHaveAttribute('aria-pressed', 'true')
  })

  it('waits for one flag to save before allowing another decision', async () => {
    sessionStore.signIn(sessionFor(maya))
    let finish!: (r: Response) => void
    const fetchMock = vi.fn((_url: string, init?: RequestInit) =>
      init?.method === 'POST' ? new Promise<Response>((resolve) => (finish = resolve)) : Promise.resolve(jsonResponse(detail())),
    )
    vi.stubGlobal('fetch', fetchMock)
    renderPage()

    const [, rate, urgency] = await screen.findAllByRole('article')
    await userEvent.click(within(rate).getByRole('button', { name: 'Confirm issue' }))
    // While it saves, other flags and the decision wait.
    expect(within(urgency).getByRole('button', { name: 'Confirm issue' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reject…' })).toBeDisabled()

    finish(jsonResponse(detail()))
    await waitFor(() => expect(within(screen.getAllByRole('article')[2]).getByRole('button', { name: 'Confirm issue' })).toBeEnabled())
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(1)
  })

  it('shows why approve is disabled, from the server', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail())
    renderPage()

    const approve = await screen.findByRole('button', { name: 'Approve' })
    expect(approve).toBeDisabled()
    expect(approve).toHaveAccessibleDescription('3 flags still open.')
  })

  it('asks to reload when the submission changed meanwhile', async () => {
    sessionStore.signIn(sessionFor(maya))
    const fetchMock = stubApi(detail(), () =>
      jsonResponse({ detail: 'It was updated to v2 while you were reviewing. Reload to see the latest.', code: 'stale_version' }, 409),
    )
    renderPage()

    await userEvent.click(within((await screen.findAllByRole('article'))[1]).getByRole('button', { name: 'Confirm issue' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('updated to v2')
    await userEvent.click(screen.getByRole('button', { name: 'Reload' }))

    expect(await screen.findAllByRole('article')).toHaveLength(3)
    expect(fetchMock.mock.calls.filter(([url, init]) => url === '/api/submissions/7' && init?.method === 'GET')).toHaveLength(2)
    expect(screen.queryByText(/updated to v2/)).not.toBeInTheDocument()
  })

  it('rejecting shows the server\'s reason in the dialog, then the new status', async () => {
    sessionStore.signIn(sessionFor(maya))
    let attempts = 0
    stubApi(detail(), () =>
      ++attempts === 1
        ? jsonResponse({ detail: "Add a note saying why it's rejected.", code: 'reason_required' }, 422)
        : jsonResponse(detail({ status: 'rejected' })),
    )
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Reject…' }))
    const dialog = await screen.findByRole('dialog', { name: 'Reject this submission?' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reject' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent("Add a note saying why it's rejected.")

    await userEvent.type(within(dialog).getByLabelText(/Why is it rejected/), 'Guaranteed approval')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reject' }))
    expect(await screen.findByText('Rejected')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('is read-only for the submitter', async () => {
    sessionStore.signIn(sessionFor(priya))
    stubApi(detail({ allowed_actions: { ...detail().allowed_actions, decide_flags: { allowed: false, reason: 'Only compliance reviewers can review.' } } }))
    renderPage()

    expect(await screen.findByText(/Found by the automatic pre-check/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Confirm issue' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Decision' })).not.toBeInTheDocument()
  })

  it('confirms a fresh submission and what the pre-check found', async () => {
    sessionStore.signIn(sessionFor(priya))
    stubApi(detail())
    renderPage({ pathname: '/submissions/7', state: { justSubmitted: true } })
    expect(await screen.findByText(/Submitted for review. The pre-check found 3 possible issues/)).toBeInTheDocument()
  })

  it('shows a reviewer what changed since they last reviewed', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(
      detail({
        current_version: { ...detail().current_version, version_no: 2, copy_text: 'Consolidate your debt. Rates as low as 5.99% APR. Act now!' },
        baseline: { version_no: 1, copy_text: 'Consolidate your debt. Rates as low as 5.99%. Act now!' },
      }),
    )
    renderPage()

    expect(await screen.findByText(/Updated to v2 since you last reviewed \(v1\)/)).toBeInTheDocument()
    const changes = screen.getByRole('region', { name: /What changed since you last reviewed · v1 → v2/ })
    expect(within(changes).getByText((_, el) => el?.tagName === 'INS' && el.textContent === '[added: 5.99% APR.]')).toBeInTheDocument()
    expect(within(changes).getByText((_, el) => el?.tagName === 'DEL' && el.textContent === '[removed: 5.99%.]')).toBeInTheDocument()
  })

  it('lets the submitter resubmit with changes as a new version', async () => {
    sessionStore.signIn(sessionFor(priya))
    const requested = detail({ status: 'changes_requested', allowed_actions: { ...detail().allowed_actions, update: { allowed: true, reason: null } } })
    const resubmitted = detail({
      status: 'in_review',
      current_version: { ...detail().current_version, version_no: 2 },
      flags: [flag({ status: 'dismissed', carried_over: true, decision_reason: null })],
    })
    const fetchMock = stubApi(requested, () => jsonResponse(resubmitted, 201))
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Resubmit with changes' }))
    const editor = screen.getByLabelText(/Edit the copy/)
    expect(editor).toHaveValue(COPY)
    expect(screen.getByRole('button', { name: 'Resubmit for review' })).toBeDisabled() // nothing changed yet
    await userEvent.clear(editor)
    await userEvent.type(editor, 'Rates as low as 5.99% APR.')
    await userEvent.click(screen.getByRole('button', { name: 'Resubmit for review' }))

    expect(posts(fetchMock)).toEqual([['/api/submissions/7/versions', { copy_text: 'Rates as low as 5.99% APR.', expected_version_no: 1 }]])
    expect(await screen.findByText(/Saved v2 and sent back for review. The pre-check found 1 possible issue; 1 kept its earlier decision./)).toBeInTheDocument()
    expect(screen.queryByLabelText(/Edit the copy/)).not.toBeInTheDocument()
  })

  it("keeps the editor open with the server's reason when a version is refused", async () => {
    sessionStore.signIn(sessionFor(priya))
    stubApi(detail({ allowed_actions: { ...detail().allowed_actions, update: { allowed: true, reason: null } } }), () =>
      jsonResponse({ detail: 'Nothing changed. Edit the copy before saving a new version.', code: 'identical_copy' }, 409),
    )
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Update copy' }))
    await userEvent.type(screen.getByLabelText(/Edit the copy/), ' ')
    await userEvent.click(screen.getByRole('button', { name: 'Save as v2' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Nothing changed.')
    expect(screen.getByLabelText(/Edit the copy/)).toHaveValue(COPY + ' ')
  })

  it('keeps the draft through a reload when the copy changed meanwhile, then saves on the latest version', async () => {
    sessionStore.signIn(sessionFor(priya))
    const editable = { ...detail().allowed_actions, update: { allowed: true, reason: null } }
    let current = detail({ allowed_actions: editable })
    // Refuses the save as stale until it's for v2; GET returns whatever `current` is now.
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        const body = JSON.parse(String(init.body))
        return Promise.resolve(
          body.expected_version_no === 2
            ? jsonResponse(detail({ current_version: { ...current.current_version, version_no: 3, copy_text: body.copy_text } }), 201)
            : jsonResponse({ detail: "It's at v2 now, not v1. Reload to edit the latest.", code: 'stale_version' }, 409),
        )
      }
      return Promise.resolve(jsonResponse(current))
    })
    vi.stubGlobal('fetch', fetchMock)
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Update copy' }))
    await userEvent.clear(screen.getByLabelText(/Edit the copy/))
    await userEvent.type(screen.getByLabelText(/Edit the copy/), 'My draft')
    await userEvent.click(screen.getByRole('button', { name: 'Save as v2' }))
    expect(await screen.findByText(/at v2 now/, { selector: 'span' })).toBeInTheDocument()

    current = detail({ allowed_actions: editable, current_version: { ...detail().current_version, version_no: 2, copy_text: 'Someone else edited' } })
    await userEvent.click(screen.getByRole('button', { name: 'Reload' }))
    expect(await screen.findByLabelText(/Edit the copy/)).toHaveValue('My draft')

    // The draft is still based on v1: saving waits until they've seen what v2 changed and chosen.
    expect(screen.getByText(/You started this draft on v1. v2 was saved since/)).toBeInTheDocument()
    expect(screen.getByRole('region', { name: /Saved since you started · v1 → v2/ })).toHaveTextContent('[added: Someone]')
    expect(screen.getByRole('button', { name: 'Save as v3' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Keep my draft, replacing v2' }))

    await userEvent.click(screen.getByRole('button', { name: 'Save as v3' }))
    expect(posts(fetchMock).at(-1)).toEqual(['/api/submissions/7/versions', { copy_text: 'My draft', expected_version_no: 2 }])
    expect(await screen.findByText(/Saved v3/)).toBeInTheDocument()
  })

  /** The first save is refused as stale; Reload then shows `next` (a newer version). */
  async function draftThenStale(next: SubmissionDetail) {
    const editable = { ...detail().allowed_actions, update: { allowed: true, reason: null } }
    let current = detail({ allowed_actions: editable })
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init?: RequestInit) =>
        Promise.resolve(init?.method === 'POST' ? jsonResponse({ detail: "It's at v2 now, not v1.", code: 'stale_version' }, 409) : jsonResponse(current)),
      ),
    )
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Update copy' }))
    await userEvent.type(screen.getByLabelText(/Edit the copy/), ' more')
    await userEvent.click(screen.getByRole('button', { name: 'Save as v2' }))
    current = next
    await userEvent.click(await screen.findByRole('button', { name: 'Reload' }))
    await screen.findByLabelText(/Edit the copy/)
    return editable
  }

  it('can drop an outdated draft and edit the latest version instead', async () => {
    sessionStore.signIn(sessionFor(priya))
    const editable = { ...detail().allowed_actions, update: { allowed: true, reason: null } }
    await draftThenStale(detail({ allowed_actions: editable, current_version: { ...detail().current_version, version_no: 2, copy_text: 'Latest copy' } }))

    await userEvent.click(screen.getByRole('button', { name: 'Discard my draft and edit v2' }))
    expect(screen.getByLabelText(/Edit the copy/)).toHaveValue('Latest copy')
    expect(screen.queryByText(/You started this draft/)).not.toBeInTheDocument()
  })

  it('keeps the draft but stops saving, with the reason, when updates are no longer allowed', async () => {
    sessionStore.signIn(sessionFor(priya))
    const reason = "It's final. Start a new submission from this copy instead."
    await draftThenStale(
      detail({
        status: 'rejected',
        current_version: { ...detail().current_version, version_no: 2 },
        allowed_actions: { ...detail().allowed_actions, update: { allowed: false, reason } },
      }),
    )

    expect(screen.getByLabelText(/Edit the copy/)).toHaveValue(COPY + ' more')
    expect(screen.getByLabelText(/Edit the copy/)).toHaveAccessibleDescription(expect.stringContaining(reason))
    expect(screen.getByRole('button', { name: 'Save as v3' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /Keep my draft/ })).not.toBeInTheDocument()
  })

  it('offers no editing when the server says no', async () => {
    sessionStore.signIn(sessionFor(priya))
    stubApi(detail({ allowed_actions: { ...detail().allowed_actions, update: { allowed: false, reason: 'Only the person who submitted it can update it.' } } }))
    renderPage()
    await screen.findAllByRole('article')
    expect(screen.queryByRole('button', { name: /Update copy|Resubmit/ })).not.toBeInTheDocument()
  })

  it('offers to start again from a rejected submission', async () => {
    sessionStore.signIn(sessionFor(priya))
    stubApi(detail({ status: 'rejected', allowed_actions: { ...detail().allowed_actions, start_again: { allowed: true, reason: null } } }))
    render(
      <MemoryRouter initialEntries={['/submissions/7']}>
        <Routes>
          <Route path="/submissions/:id" element={<SubmissionPage />} />
          <Route path="/submissions/new" element={<StateOf />} />
        </Routes>
      </MemoryRouter>,
    )
    await userEvent.click(await screen.findByRole('link', { name: 'Start a new submission from this copy' }))
    expect(screen.getByTestId('state')).toHaveTextContent(`"id":7`)
    expect(screen.getByTestId('state')).toHaveTextContent(`"copy":"${COPY}"`)
  })

  it('offers starting again only when the server allows it', async () => {
    sessionStore.signIn(sessionFor(priya))
    stubApi(detail({ status: 'rejected' })) // the fixture's start_again is not allowed
    renderPage()
    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByRole('link', { name: 'Start a new submission from this copy' })).not.toBeInTheDocument()
  })

  it('says when there are no flags that a person still approves it', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail({ flags: [] }))
    renderPage()
    expect(await screen.findByText(/A person still reviews and approves it/)).toBeInTheDocument()
  })

  it('explains a submission that is missing or not visible in this role', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail())
    renderPage('/submissions/99')
    expect(await screen.findByRole('alert')).toHaveTextContent("isn't visible in the role you're using")
  })

  it('shows a dismissal reason to staff', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubApi(detail({ flags: [flag({ status: 'dismissed', decided_by: { id: 2, name: 'Alex Rivera' }, decision_reason: 'In the footer' })] }))
    renderPage()
    expect(await screen.findByText(/In the footer/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reopen' })).toBeInTheDocument()
  })
})
