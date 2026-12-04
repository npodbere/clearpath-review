import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { Membership } from '../../api/types'
import { sessionStore } from '../../session/store'
import { detail, jsonResponse, maya, samLendFinder, sessionFor } from '../../tests/fixtures'
import NewSubmissionPage from '../NewSubmissionPage'

const priya: Membership = { membership_id: 3, user_id: 3, name: 'Priya Shah', role: 'marketer', affiliate: null, description: '' }

function Opened() {
  const location = useLocation()
  return <p>Opened {location.pathname} {JSON.stringify(location.state)}</p>
}

function renderForm(who: Membership, state?: unknown) {
  sessionStore.signIn(sessionFor(who))
  return render(
    <MemoryRouter initialEntries={[{ pathname: '/submissions/new', state }]}>
      <Routes>
        <Route path="/submissions/new" element={<NewSubmissionPage />} />
        <Route path="/submissions/:id" element={<Opened />} />
      </Routes>
    </MemoryRouter>,
  )
}

async function fillIn() {
  await userEvent.type(screen.getByLabelText('Title'), 'Spring debt email')
  await userEvent.selectOptions(screen.getByLabelText('Product'), 'personal_loan')
  await userEvent.selectOptions(screen.getByLabelText('Channel'), 'email')
  await userEvent.type(screen.getByLabelText('Launch date'), '2099-01-15')
  await userEvent.type(screen.getByLabelText('Marketing copy'), 'Rates as low as 5.99%.')
}

describe('NewSubmissionPage', () => {
  it('submits and opens the new submission with its pre-check', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(detail({ id: 42 }), 201))
    vi.stubGlobal('fetch', fetchMock)
    renderForm(priya)

    await fillIn()
    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))

    expect(await screen.findByText(/Opened \/submissions\/42/)).toHaveTextContent('"justSubmitted":true')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/submissions')
    expect(JSON.parse(init.body)).toEqual({
      title: 'Spring debt email',
      product: 'personal_loan',
      channel: 'email',
      launch_date: '2099-01-15',
      copy_text: 'Rates as low as 5.99%.',
    })
  })

  it('submits with Enter from a field', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(detail({ id: 42 }), 201))
    vi.stubGlobal('fetch', fetchMock)
    renderForm(priya)
    await fillIn()
    await userEvent.type(screen.getByLabelText('Title'), '{Enter}')
    expect(await screen.findByText(/Opened \/submissions\/42/)).toBeInTheDocument()
  })

  it('locks the fields while submitting', async () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
    renderForm(priya)
    await fillIn()
    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))
    for (const label of ['Title', 'Product', 'Channel', 'Launch date', 'Marketing copy']) {
      expect(screen.getByLabelText(label)).toBeDisabled()
    }
    expect(screen.getByRole('button', { name: 'Submitting…' })).toBeDisabled()
  })

  it('checks required fields before sending anything', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    renderForm(priya)

    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))
    expect(screen.getByText('Add a title.')).toBeInTheDocument()
    expect(screen.getByText('Add the marketing copy to review.')).toBeInTheDocument()
    expect(screen.getByLabelText('Title')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('Title')).toHaveAccessibleDescription('Add a title.')
    expect(screen.getByLabelText('Title')).toHaveFocus() // the first invalid field
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('marks the fields as required and clears a field\'s error once it is edited', async () => {
    vi.stubGlobal('fetch', vi.fn())
    renderForm(priya)
    for (const label of ['Title', 'Product', 'Channel', 'Launch date', 'Marketing copy']) {
      expect(screen.getByLabelText(label)).toBeRequired()
    }
    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))
    await userEvent.type(screen.getByLabelText('Title'), 'S')
    expect(screen.queryByText('Add a title.')).not.toBeInTheDocument()
    expect(screen.getByText('Add the marketing copy to review.')).toBeInTheDocument() // other errors stay
  })

  it("shows the server's reason next to the field it belongs to", async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: "The launch date can't be in the past.", code: 'launch_date_past' }, 422)))
    renderForm(priya)

    await fillIn()
    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))
    expect(await screen.findByText("The launch date can't be in the past.")).toBeInTheDocument()
    expect(screen.getByLabelText('Launch date')).toHaveAttribute('aria-invalid', 'true')
    // Focus moves to it once the fields are enabled again, so keyboard users hear the reason.
    await waitFor(() => expect(screen.getByLabelText('Launch date')).toHaveFocus())
    expect(screen.getByLabelText('Launch date')).toHaveAccessibleDescription("The launch date can't be in the past.")
  })

  it('maps field errors from validation', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse({ detail: 'title: too long', code: 'invalid_input', errors: [{ field: 'title', message: 'String should have at most 200 characters' }] }, 422),
      ),
    )
    renderForm(priya)
    await fillIn()
    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))
    expect(await screen.findByText('String should have at most 200 characters')).toBeInTheDocument()
  })

  it('starts from a rejected submission, prefilled and linked to it', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(detail({ id: 43 }), 201))
    vi.stubGlobal('fetch', fetchMock)
    renderForm(priya, { from: { id: 7, title: 'Spring email', product: 'credit_card', channel: 'social', copy: 'Old copy' } })

    expect(screen.getByText(/Starting from the rejected “Spring email”/)).toBeInTheDocument()
    expect(screen.getByLabelText('Title')).toHaveValue('Spring email (new)')
    expect(screen.getByLabelText('Product')).toHaveValue('credit_card')
    expect(screen.getByLabelText('Marketing copy')).toHaveValue('Old copy')
    await userEvent.type(screen.getByLabelText('Launch date'), '2099-01-15')
    await userEvent.click(screen.getByRole('button', { name: 'Submit for review' }))

    await screen.findByText(/Opened \/submissions\/43/)
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({ based_on_submission_id: 7, copy_text: 'Old copy' })
  })

  it('keeps a prefilled title from a long rejected one within the limit', () => {
    renderForm(priya, { from: { id: 7, title: 'x'.repeat(200), product: 'credit_card', channel: 'social', copy: 'Old copy' } })

    const title = (screen.getByLabelText('Title') as HTMLInputElement).value
    expect(title).toHaveLength(200)
    expect(title.endsWith(' (new)')).toBe(true)
  })

  it('says which partner an affiliate submits for', () => {
    vi.stubGlobal('fetch', vi.fn())
    renderForm(samLendFinder)
    expect(screen.getByText(/Submitting for LendFinder/)).toBeInTheDocument()
  })

  it('tells reviewers to switch roles', () => {
    vi.stubGlobal('fetch', vi.fn())
    renderForm(maya)
    expect(screen.getByText(/Reviewers don't submit marketing/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Submit for review' })).not.toBeInTheDocument()
  })
})
