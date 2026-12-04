import { describe, expect, it, vi } from 'vitest'
import { jordanMarketer, jordanReviewer, maya, sessionFor } from '../../tests/fixtures'

describe('session store', () => {
  it('keeps the session in this tab\'s storage', async () => {
    const { sessionStore } = await import('../store')
    sessionStore.signIn(sessionFor(maya))
    expect(JSON.parse(sessionStorage.getItem('clearpath.session')!)).toMatchObject({ token: 'token-1' })

    sessionStore.signOut()
    expect(sessionStorage.getItem('clearpath.session')).toBeNull()
  })

  it('restores the session after a page reload', async () => {
    sessionStorage.setItem('clearpath.session', JSON.stringify(sessionFor(maya)))
    vi.resetModules()
    const { sessionStore } = await import('../store')
    expect(sessionStore.get().session?.user.name).toBe('Maya Chen')
    sessionStore.signOut()
  })

  it.each(['not json', '{"token": 1}', '{}'])('treats unreadable saved data (%s) as signed out', async (raw) => {
    sessionStorage.setItem('clearpath.session', raw)
    vi.resetModules()
    const { sessionStore } = await import('../store')
    expect(sessionStore.get().session).toBeNull()
  })

  it.each([
    ['a role without an id', { actingAs: { ...maya, membership_id: 'x' } }],
    ['a person without a name', { user: { id: 1 } }],
    ['roles that are not a list', { memberships: { 0: maya } }],
    ['a broken role in the list', { memberships: [maya, { role: 'admin' }] }],
  ])('treats saved data with %s as signed out', async (_, broken) => {
    sessionStorage.setItem('clearpath.session', JSON.stringify({ ...sessionFor(maya), ...broken }))
    vi.resetModules()
    const { sessionStore } = await import('../store')
    expect(sessionStore.get().session).toBeNull()
  })

  it('falls back to the active role when the saved list of roles is missing', async () => {
    const { memberships: _, ...saved } = sessionFor(jordanReviewer, [jordanMarketer, jordanReviewer])
    sessionStorage.setItem('clearpath.session', JSON.stringify(saved))
    vi.resetModules()
    const { sessionStore } = await import('../store')
    expect(sessionStore.get().session?.memberships).toEqual([jordanReviewer])
    sessionStore.signOut()
  })

  it('keeps working when storage is full or blocked', async () => {
    const { sessionStore } = await import('../store')
    const listener = vi.fn()
    const unsubscribe = sessionStore.subscribe(listener)
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('full', 'QuotaExceededError')
    })
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => {
      throw new DOMException('blocked', 'SecurityError')
    })

    sessionStore.signIn(sessionFor(maya))
    expect(sessionStore.get().session?.user.name).toBe('Maya Chen')
    sessionStore.signOut()
    expect(sessionStore.get().session).toBeNull()
    expect(listener).toHaveBeenCalledTimes(2)
    unsubscribe()
  })

  it('tells subscribers when the session changes', async () => {
    const { sessionStore } = await import('../store')
    const listener = vi.fn()
    const unsubscribe = sessionStore.subscribe(listener)
    sessionStore.signIn(sessionFor(maya))
    unsubscribe()
    sessionStore.signOut()
    expect(listener).toHaveBeenCalledTimes(1)
  })
})
