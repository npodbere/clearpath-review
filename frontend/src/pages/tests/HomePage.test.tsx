import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { SubmissionSummary } from '../../api/types'
import { sessionStore } from '../../session/store'
import { jsonResponse, maya, sessionFor } from '../../tests/fixtures'
import HomePage from '../HomePage'

const row: SubmissionSummary = {
  id: 7,
  title: 'Spring debt email',
  product: 'personal_loan',
  channel: 'email',
  status: 'in_review',
  launch_date: '2026-12-01',
  overdue: true,
  affiliate: { id: 1, name: 'LendFinder' },
  submitted_by: { id: 5, name: 'Sam Ortiz' },
  current_version_no: 1,
  open_flags: 2,
  total_flags: 3,
  updated_at: '2026-12-03T18:00:00Z',
}

function renderHome() {
  sessionStore.signIn(sessionFor(maya))
  return render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  )
}

describe('HomePage', () => {
  it('lists what this role may see, linking to each submission', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse([row])))
    renderHome()

    expect(await screen.findByRole('link', { name: 'Spring debt email' })).toHaveAttribute('href', '/submissions/7')
    expect(screen.getByText('2 of 3')).toBeInTheDocument()
    expect(screen.getByText('Overdue')).toBeInTheDocument()
    expect(screen.getByText(/LendFinder/)).toBeInTheDocument()
  })

  it('has an empty state', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse([])))
    renderHome()
    expect(await screen.findByText('Nothing here yet.')).toBeInTheDocument()
  })

  it('offers a retry when the list cannot load', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new TypeError('offline')).mockResolvedValueOnce(jsonResponse([row])))
    renderHome()
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach the server.")
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('link', { name: 'Spring debt email' })).toBeInTheDocument()
  })
})
