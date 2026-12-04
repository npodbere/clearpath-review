// The one way the UI talks to the API. It adds who you are (Authorization) and which role you're
// using (X-Membership-Id), and turns every failure into an ApiError with a readable message.
// A 401 ends the session here, so the app sends you back to the picker with the reason.

import { isExpired, sessionStore } from '../session/store'
import type { ErrorBody, FieldError } from './types'

export const SESSION_EXPIRED = 'Your session expired. Pick a person again.'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  /** Per-field problems, for forms to show next to each field. */
  readonly fields: FieldError[]

  constructor(status: number, code: string, message: string, fields: FieldError[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  /** false for the two open endpoints used before signing in. */
  auth?: boolean
  signal?: AbortSignal
}

export async function api<T>(path: string, { method = 'GET', body, auth = true, signal }: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let token: string | null = null
  if (auth) {
    const { session } = sessionStore.get()
    if (!session) throw new ApiError(401, 'sign_in_required', 'Sign in required. Pick a person to continue.')
    if (isExpired(session)) {
      // Don't send a request we know will fail (e.g. a tab left open overnight).
      sessionStore.signOut(SESSION_EXPIRED)
      throw new ApiError(401, 'session_expired', SESSION_EXPIRED)
    }
    token = session.token
    headers.Authorization = `Bearer ${session.token}`
    headers['X-Membership-Id'] = String(session.actingAs.membership_id)
  }

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', "Can't reach the server. Check your connection and try again.")
  }

  if (!response.ok) {
    const error = await toApiError(response)
    // Only end the session that made this request: a slow response from before a new sign-in
    // must not sign out the person who is using the tab now.
    if (response.status === 401 && token !== null && sessionStore.get().session?.token === token) {
      sessionStore.signOut(error.message)
    }
    throw error
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

async function toApiError(response: Response): Promise<ApiError> {
  const fallback = `Something went wrong (${response.status}). Try again.`
  try {
    const body = (await response.json()) as Partial<ErrorBody>
    // FastAPI's own validation errors have a list in `detail`; only show strings to people.
    const message = typeof body.detail === 'string' ? body.detail : fallback
    const fields = Array.isArray(body.errors) ? body.errors.filter((e) => typeof e?.field === 'string' && typeof e?.message === 'string') : []
    return new ApiError(response.status, body.code ?? 'error', message, fields)
  } catch {
    return new ApiError(response.status, 'error', fallback)
  }
}
