import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { sessionStore } from '../../session/store'
import { allMemberships, jsonResponse, maya, sessionFor } from '../../tests/fixtures'
import PickerPage from '../PickerPage'

function renderPicker() {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <Routes>
        <Route path="/" element={<PickerPage />} />
        <Route path="/home" element={<p>Home page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

function stubApi(sessionStatus = 200) {
  const fetchMock = vi.fn((url: string) => {
    if (url === '/api/memberships') return Promise.resolve(jsonResponse(allMemberships))
    if (url === '/api/session') {
      return Promise.resolve(
        sessionStatus === 200
          ? jsonResponse({ token: 'jordan-token', expires_at: '2099-01-01T00:00:00Z', user: { id: 4, name: 'Jordan Lee' } })
          : jsonResponse({ detail: "That person doesn't exist. Reload the list and pick again.", code: 'person_not_found' }, 404),
      )
    }
    return Promise.reject(new Error(`unexpected ${url}`))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('PickerPage', () => {
  it('groups people by team, with a person who has two roles in both groups', async () => {
    stubApi()
    renderPicker()

    const compliance = await screen.findByRole('region', { name: 'Compliance' })
    const marketing = screen.getByRole('region', { name: 'Marketing' })
    const affiliates = screen.getByRole('region', { name: 'Affiliate partners' })

    expect(within(compliance).getAllByRole('button').map((b) => b.textContent)).toEqual([
      expect.stringContaining('Maya Chen'),
      expect.stringContaining('Jordan Lee'),
    ])
    expect(within(marketing).getByRole('button', { name: /Jordan Lee/ })).toBeInTheDocument()
    expect(within(affiliates).getByRole('button', { name: /Sam Ortiz.*Affiliate · LendFinder/ })).toBeInTheDocument()
  })

  it('signs in as the picked role and opens the home page', async () => {
    const fetchMock = stubApi()
    renderPicker()

    const compliance = await screen.findByRole('region', { name: 'Compliance' })
    await userEvent.click(within(compliance).getByRole('button', { name: /Jordan Lee/ }))

    expect(await screen.findByText('Home page')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/session', expect.objectContaining({ body: '{"user_id":4}' }))
    const { session } = sessionStore.get()
    expect(session?.token).toBe('jordan-token')
    expect(session?.actingAs).toMatchObject({ membership_id: 5, role: 'reviewer' })
    expect(session?.memberships.map((m) => m.membership_id)).toEqual([4, 5]) // both of Jordan's roles
  })

  it('shows why you were sent back, e.g. an expired session', async () => {
    stubApi()
    sessionStore.signOut('Your session expired. Pick a person again.')
    renderPicker()

    expect(screen.getByRole('status')).toHaveTextContent('Your session expired.')
  })

  it('shows a sign-in error and reloads the list when the person no longer exists', async () => {
    const fetchMock = stubApi(404)
    renderPicker()

    await userEvent.click(await screen.findByRole('button', { name: /Maya Chen/ }))

    expect(await screen.findByRole('alert')).toHaveTextContent("That person doesn't exist.")
    expect(sessionStore.get().session).toBeNull()
    expect(fetchMock.mock.calls.filter(([url]) => url === '/api/memberships')).toHaveLength(2)
  })

  it('offers a retry when the list cannot load', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new TypeError('offline')).mockResolvedValueOnce(jsonResponse(allMemberships)))
    renderPicker()

    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach the server.")
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('region', { name: 'Compliance' })).toBeInTheDocument()
  })

  it('skips the picker when this tab is already signed in', () => {
    stubApi()
    sessionStore.signIn(sessionFor(maya))
    renderPicker()

    expect(screen.getByText('Home page')).toBeInTheDocument()
  })
})
