import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import QueuePage from '../../pages/QueuePage'
import { sessionStore } from '../../session/store'
import { jordanMarketer, jordanReviewer, jsonResponse, maya, samLendFinder, sessionFor } from '../../tests/fixtures'
import AppLayout from '../AppLayout'

function renderApp() {
  return render(
    <MemoryRouter initialEntries={['/home']}>
      <Routes>
        <Route path="/" element={<p>Picker</p>} />
        <Route element={<AppLayout />}>
          <Route path="/home" element={<QueuePage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

function stubMe(body: unknown, status = 200) {
  const fetchMock = vi.fn((url: string) => {
    if (url === '/api/me') return Promise.resolve(jsonResponse(body, status))
    if (url === '/api/affiliates') return Promise.resolve(jsonResponse([]))
    if (url.startsWith('/api/submissions/counts')) return Promise.resolve(jsonResponse({ needs_review: 0, waiting: 0, done: 0 }))
    if (url.startsWith('/api/submissions')) return Promise.resolve(jsonResponse([]))
    return Promise.resolve(jsonResponse({ ok: true }))
  })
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
    expect(screen.queryByRole('button', { name: /Change role/ })).not.toBeInTheDocument() // one role: no menu
  })

  it('shows only the affiliate partner\'s work in an affiliate role', () => {
    stubMe({ user: { id: 5, name: 'Sam Ortiz' }, memberships: [samLendFinder], acting_as: samLendFinder })
    sessionStore.signIn(sessionFor(samLendFinder))
    renderApp()

    expect(screen.getByRole('heading', { name: 'LendFinder submissions' })).toBeInTheDocument()
  })

  it('lets a person with two roles switch with "View as"', async () => {
    stubMe({ user: { id: 4, name: 'Jordan Lee' }, memberships: [jordanMarketer, jordanReviewer], acting_as: jordanMarketer })
    sessionStore.signIn(sessionFor(jordanMarketer, [jordanMarketer, jordanReviewer]))
    renderApp()
    expect(screen.getByRole('heading', { name: 'My submissions' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /acting as Marketer. Change role/ }))
    await userEvent.click(await screen.findByRole('menuitemradio', { name: /Compliance reviewer/ }))

    expect(screen.getByRole('heading', { name: 'Review queue' })).toBeInTheDocument()
    expect(sessionStore.get().session?.actingAs.membership_id).toBe(5)
  })

  it('switching role with "View as" opens the home page for the new role', async () => {
    stubMe({ user: { id: 4, name: 'Jordan Lee' }, memberships: [jordanMarketer, jordanReviewer], acting_as: jordanMarketer })
    sessionStore.signIn(sessionFor(jordanMarketer, [jordanMarketer, jordanReviewer]))
    render(
      <MemoryRouter initialEntries={['/submissions/7']}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/home" element={<p>Home page</p>} />
            <Route path="/submissions/:id" element={<p>A submission</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole('button', { name: /Change role/ }))
    await userEvent.click(await screen.findByRole('menuitemradio', { name: /Compliance reviewer/ }))
    expect(screen.getByText('Home page')).toBeInTheDocument()
  })

  it('links to Home and Submissions, marking the current one', () => {
    stubMe({ user: { id: 1, name: 'Maya Chen' }, memberships: [maya], acting_as: maya })
    sessionStore.signIn(sessionFor(maya))
    renderApp()

    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Home' })).toHaveAttribute('aria-current', 'page')
    expect(within(nav).getByRole('link', { name: 'Submissions' })).toHaveAttribute('href', '/submissions')
  })

  it('keeps a role picked with "View as" while the session check was still loading', async () => {
    let respond!: (r: Response) => void
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        url === '/api/me' ? new Promise<Response>((resolve) => (respond = resolve)) : Promise.resolve(jsonResponse([])),
      ),
    )
    sessionStore.signIn(sessionFor(jordanMarketer, [jordanMarketer, jordanReviewer]))
    renderApp()

    await userEvent.click(screen.getByRole('button', { name: /acting as Marketer. Change role/ }))
    await userEvent.click(await screen.findByRole('menuitemradio', { name: /Compliance reviewer/ }))
    // The check started as the marketer, and answers for the marketer.
    respond(jsonResponse({ user: { id: 4, name: 'Jordan Lee' }, memberships: [jordanMarketer, jordanReviewer], acting_as: jordanMarketer }))

    await waitFor(() => expect(vi.mocked(fetch).mock.calls.filter(([url]) => url === '/api/me')).toHaveLength(1))
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(sessionStore.get().session?.actingAs.membership_id).toBe(jordanReviewer.membership_id)
    expect(screen.getByRole('heading', { name: 'Review queue' })).toBeInTheDocument()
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

  it('resets the demo data only after confirming', async () => {
    const fetchMock = stubMe({ user: { id: 1, name: 'Maya Chen' }, memberships: [maya], acting_as: maya })
    sessionStore.signIn(sessionFor(maya))
    renderApp()

    await userEvent.click(screen.getByRole('button', { name: 'Reset demo' }))
    const dialog = await screen.findByRole('alertdialog', { name: 'Reset the demo data?' })
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(dialog).not.toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalledWith('/api/demo/reset', expect.anything())

    await userEvent.click(screen.getByRole('button', { name: 'Reset demo' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Reset demo data' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Demo data restored.')
    expect(fetchMock).toHaveBeenCalledWith('/api/demo/reset', expect.objectContaining({ method: 'POST' }))
    expect(sessionStore.get().session).not.toBeNull() // you stay signed in
  })

  it('shows the success message for the full time after each reset, even back to back', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      stubMe({ user: { id: 1, name: 'Maya Chen' }, memberships: [maya], acting_as: maya })
      sessionStore.signIn(sessionFor(maya))
      renderApp()

      async function resetOnce() {
        await user.click(screen.getByRole('button', { name: 'Reset demo' }))
        await user.click(await screen.findByRole('button', { name: 'Reset demo data' }))
        await screen.findByText('Demo data restored.')
      }

      await resetOnce()
      await act(() => vi.advanceTimersByTime(3000))
      await resetOnce()
      await act(() => vi.advanceTimersByTime(3000)) // 6s after the first reset, 3s after the second
      expect(screen.getByRole('status')).toHaveTextContent('Demo data restored.')
      await act(() => vi.advanceTimersByTime(1500))
      expect(screen.getByRole('status')).toHaveTextContent('')
    } finally {
      vi.useRealTimers()
    }
  })
})
