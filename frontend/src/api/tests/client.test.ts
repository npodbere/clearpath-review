import { describe, expect, it, vi } from 'vitest'
import { sessionStore } from '../../session/store'
import { jordanMarketer, jordanReviewer, jsonResponse, maya, sessionFor } from '../../tests/fixtures'
import { api, ApiError, SESSION_EXPIRED } from '../client'

function stubFetch(...responses: (Response | Error)[]) {
  const fetchMock = vi.fn()
  for (const r of responses) {
    if (r instanceof Error) fetchMock.mockRejectedValueOnce(r)
    else fetchMock.mockResolvedValueOnce(r)
  }
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function sentHeaders(fetchMock: ReturnType<typeof vi.fn>): Record<string, string> {
  return (fetchMock.mock.calls[0][1] as RequestInit).headers as Record<string, string>
}

describe('api client', () => {
  it('sends who you are and which role you are using', async () => {
    sessionStore.signIn(sessionFor(jordanReviewer, [jordanMarketer, jordanReviewer]))
    const fetchMock = stubFetch(jsonResponse({ ok: true }))

    await api('/api/me')

    expect(sentHeaders(fetchMock)).toMatchObject({ Authorization: 'Bearer token-4', 'X-Membership-Id': '5' })
  })

  it('sends the new role after "View as", with the same token', async () => {
    sessionStore.signIn(sessionFor(jordanMarketer, [jordanMarketer, jordanReviewer]))
    sessionStore.actAs(jordanReviewer)
    const fetchMock = stubFetch(jsonResponse({ ok: true }))

    await api('/api/me')

    expect(sentHeaders(fetchMock)).toMatchObject({ Authorization: 'Bearer token-4', 'X-Membership-Id': '5' })
  })

  it('sends no credentials to the open endpoints', async () => {
    sessionStore.signIn(sessionFor(maya))
    const fetchMock = stubFetch(jsonResponse([]))

    await api('/api/memberships', { auth: false })

    expect(sentHeaders(fetchMock)).not.toHaveProperty('Authorization')
    expect(sentHeaders(fetchMock)).not.toHaveProperty('X-Membership-Id')
  })

  it('sends JSON bodies', async () => {
    const fetchMock = stubFetch(jsonResponse({}))

    await api('/api/session', { method: 'POST', body: { user_id: 1 }, auth: false })

    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect(init.method).toBe('POST')
    expect(init.body).toBe('{"user_id":1}')
    expect(sentHeaders(fetchMock)['Content-Type']).toBe('application/json')
  })

  it('turns API errors into ApiError with the code and readable detail', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubFetch(jsonResponse({ detail: 'This action needs the reviewer role.', code: 'wrong_role' }, 403))

    const error = await api('/api/x').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 403, code: 'wrong_role', message: 'This action needs the reviewer role.' })
    expect(sessionStore.get().session).not.toBeNull() // a 403 doesn't sign you out
  })

  it('never shows raw validation lists or non-JSON bodies to people', async () => {
    stubFetch(jsonResponse({ detail: [{ loc: ['body'], msg: 'bad' }] }, 422), new Response('<html>', { status: 502 }))

    await expect(api('/api/session', { auth: false })).rejects.toMatchObject({ message: 'Something went wrong (422). Try again.' })
    await expect(api('/api/session', { auth: false })).rejects.toMatchObject({ status: 502, message: 'Something went wrong (502). Try again.' })
  })

  it('reports a network failure as a readable error', async () => {
    stubFetch(new TypeError('Failed to fetch'))

    await expect(api('/api/memberships', { auth: false })).rejects.toMatchObject({ status: 0, code: 'network_error' })
  })

  it('ends the session on a 401 and keeps the reason for the picker', async () => {
    sessionStore.signIn(sessionFor(maya))
    stubFetch(jsonResponse({ detail: 'Invalid session. Pick a person again.', code: 'invalid_session' }, 401))

    await expect(api('/api/me')).rejects.toMatchObject({ status: 401 })

    expect(sessionStore.get()).toEqual({ session: null, notice: 'Invalid session. Pick a person again.' })
    expect(sessionStorage.length).toBe(0)
  })

  it('does not sign out a newer session when an older request gets a 401', async () => {
    sessionStore.signIn(sessionFor(maya))
    let respond!: (r: Response) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => (respond = resolve))))

    const stale = api('/api/me')
    sessionStore.signIn(sessionFor(jordanMarketer)) // someone else signs in while it's in flight
    respond(jsonResponse({ detail: 'Invalid session.', code: 'invalid_session' }, 401))
    await expect(stale).rejects.toMatchObject({ status: 401 })

    expect(sessionStore.get().session?.user.name).toBe('Jordan Lee')
  })

  it('does not send a request with an expired token', async () => {
    sessionStore.signIn(sessionFor(maya, [maya], { expiresAt: new Date(Date.now() - 1000).toISOString() }))
    const fetchMock = stubFetch()

    await expect(api('/api/me')).rejects.toMatchObject({ status: 401, code: 'session_expired' })

    expect(fetchMock).not.toHaveBeenCalled()
    expect(sessionStore.get()).toEqual({ session: null, notice: SESSION_EXPIRED })
  })

  it('refuses a protected request when nobody is signed in', async () => {
    const fetchMock = stubFetch()

    await expect(api('/api/me')).rejects.toMatchObject({ status: 401, code: 'sign_in_required' })
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
