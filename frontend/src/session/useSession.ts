import { useSyncExternalStore } from 'react'
import { sessionStore, type SessionState } from './store'

/** The current tab's session; the component re-renders when it changes. */
export function useSession(): SessionState {
  return useSyncExternalStore(sessionStore.subscribe, sessionStore.get)
}
