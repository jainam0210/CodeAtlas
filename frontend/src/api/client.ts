import createClient from 'openapi-fetch'

import { fetchApi } from './reachability'
import type { paths } from './schema'
import type { Problem } from './types'

/**
 * Typed API client. Paths, params, bodies and responses are checked against the
 * generated OpenAPI types. The session cookie is HttpOnly and sent automatically.
 */
export const api = createClient<paths>({
  baseUrl: globalThis.location?.origin ?? 'http://127.0.0.1:8765',
  credentials: 'same-origin',
  // Resolve fetch per request so interceptors installed later (MSW in tests) apply.
  fetch: fetchApi,
})

/** Thrown for non-2xx responses; carries the RFC 7807 problem body. */
export class ApiError extends Error {
  readonly problem: Problem

  constructor(problem: Problem) {
    super(problem.detail)
    this.name = 'ApiError'
    this.problem = problem
  }
}

const UNKNOWN_PROBLEM: Problem = {
  type: 'about:blank',
  title: 'Request failed',
  status: 0,
  detail: 'The server returned an unexpected response.',
  instance: null,
}

export function problemFromBody(body: unknown, status: number): Problem {
  return typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string' && body.detail.trim()
    ? { ...UNKNOWN_PROBLEM, ...body, detail: body.detail, status }
    : { ...UNKNOWN_PROBLEM, status, detail: `The server returned an unexpected response (HTTP ${status}).` }
}

/** What the AI provider itself answered, from the problem's extension members. */
export function providerAnswer(problem: Problem) {
  const { provider, provider_status: status, provider_message: message } = problem
  if (typeof provider !== 'string') return null
  return {
    provider,
    status: typeof status === 'number' ? status : null,
    message: typeof message === 'string' && message.trim() ? message : null,
  }
}

/** Unwrap an openapi-fetch result, throwing ApiError on failure (for TanStack Query). */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) {
    throw new ApiError(problemFromBody(result.error, result.response.status))
  }
  return result.data
}
