import createClient from 'openapi-fetch'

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
  fetch: (request) => globalThis.fetch(request),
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

/** Unwrap an openapi-fetch result, throwing ApiError on failure (for TanStack Query). */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) {
    const err = result.error
    const problem =
      typeof err === 'object' && err !== null && 'detail' in err
        ? (err as Problem)
        : { ...UNKNOWN_PROBLEM, status: result.response.status }
    throw new ApiError(problem)
  }
  return result.data
}
