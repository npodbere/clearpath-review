import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import HomePage from '../pages/HomePage'
import { sessionStore } from '../session/store'
import { jsonResponse, maya, samLendFinder, sessionFor } from '../test/fixtures'
import AppLayout from './AppLayout'

function renderApp() {
  return render(
    <MemoryRouter initialEntries={['/home']}>
      <Routes>
        <Route path="/" element={<p>Picker</p>} />
        <Route element={<AppLayout />}>
          <Route path="/home" element={<HomePage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

function stubMe(body: unknown, status = 200) {
  const fetchMock = vi.fn((url: string) =>
    url === '/api/me' ? Promise.resolve(jsonResponse(body, status)) : Promise.resolve(jsonResponse({ ok: true })),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('AppLayout', () => {
  it('sends people without a session to the picker', () => {
    renderApp()
    expect(screen.getByText('Picker')).toBeInTheDocument()
  })

  it('shows who you are and the home page for your role', async () => {
    stubMe({ user: { id: 1, name: 'Maya Chen' }, memberships: [maya], acting_as: maya })
    sessionStore.signIn(sessionFor(maya))
    renderApp()

    expect(screen.getByRole('banner')).toHaveTextContent('Maya ChenCompliance reviewer')
    expect(screen.getByRole('heading', { name: 'Review queue' })).toBeInTheDocument()
  })

  it('shows only the affiliate partner\'s work in an affiliate role', () => {
    stubMe({ user: { id: 5, name: 'Sam Ortiz' }, memberships: [samLendFinder], acting_as: samLendFinder })
    sessionStore.signIn(sessionFor(samLendFinder))
    renderApp()

    expect(screen.getByRole('heading', { name: 'LendFinder submissions' })).toBeInTheDocument()
  })


  it('returns to the picker with the reason when the server rejects the saved session', async () => {
    stubMe({ detail: 'Invalid session. Pick a person again.', code: 'invalid_session' }, 401)
    sessionStore.signIn(sessionFor(maya))
    renderApp()

    expect(await screen.findByText('Picker')).toBeInTheDocument()
    expect(sessionStore.get().notice).toBe('Invalid session. Pick a person again.')
  })

  it('"Switch person" signs out and opens the picker', async () => {
    stubMe({ user: { id: 1, name: 'Maya Chen' }, memberships: [maya], acting_as: maya })
    sessionStore.signIn(sessionFor(maya))
    renderApp()

    await userEvent.click(screen.getByRole('button', { name: 'Switch person' }))

    expect(screen.getByText('Picker')).toBeInTheDocument()
    expect(sessionStore.get()).toEqual({ session: null, notice: null })
  })

})
