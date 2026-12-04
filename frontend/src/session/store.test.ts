import { describe, expect, it, vi } from 'vitest'
import { maya, sessionFor } from '../test/fixtures'

describe('session store', () => {
  it('keeps the session in this tab\'s storage', async () => {
    const { sessionStore } = await import('./store')
    sessionStore.signIn(sessionFor(maya))
    expect(JSON.parse(sessionStorage.getItem('clearpath.session')!)).toMatchObject({ token: 'token-1' })

    sessionStore.signOut()
    expect(sessionStorage.getItem('clearpath.session')).toBeNull()
  })

  it('restores the session after a page reload', async () => {
    sessionStorage.setItem('clearpath.session', JSON.stringify(sessionFor(maya)))
    vi.resetModules()
    const { sessionStore } = await import('./store')
    expect(sessionStore.get().session?.user.name).toBe('Maya Chen')
    sessionStore.signOut()
  })

  it.each(['not json', '{"token": 1}', '{}'])('treats unreadable saved data (%s) as signed out', async (raw) => {
    sessionStorage.setItem('clearpath.session', raw)
    vi.resetModules()
    const { sessionStore } = await import('./store')
    expect(sessionStore.get().session).toBeNull()
  })

  it('tells subscribers when the session changes', async () => {
    const { sessionStore } = await import('./store')
    const listener = vi.fn()
    const unsubscribe = sessionStore.subscribe(listener)
    sessionStore.signIn(sessionFor(maya))
    unsubscribe()
    sessionStore.signOut()
    expect(listener).toHaveBeenCalledTimes(1)
  })
})
