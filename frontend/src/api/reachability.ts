export class ServerUnreachableError extends Error {
  constructor(cause?: unknown) {
    super('Cannot reach the CodeAtlas server.', { cause })
    this.name = 'ServerUnreachableError'
  }
}

let unreachable = false
const listeners = new Set<() => void>()

export function subscribeToReachability(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export const isServerUnreachable = () => unreachable

function setUnreachable(value: boolean) {
  if (unreachable === value) return
  unreachable = value
  listeners.forEach((listener) => listener())
}

const sessionKey = 'codeatlas-session'

export function captureSessionProof() {
  const proof = new URLSearchParams(location.hash.slice(1)).get(sessionKey)
  if (proof && /^[a-f0-9]{64}$/.test(proof)) {
    sessionStorage.setItem(sessionKey, proof)
    history.replaceState(history.state, '', location.pathname + location.search)
  }
}

export async function fetchApi(input: RequestInfo | URL, init?: RequestInit) {
  const signal = init?.signal ?? (input instanceof Request ? input.signal : undefined)
  let response: Response
  try {
    const url = new URL(input instanceof Request ? input.url : input, globalThis.location?.href)
    const proof = url.origin === globalThis.location?.origin && url.pathname.startsWith('/api/')
      ? globalThis.sessionStorage?.getItem(sessionKey) : null
    if (proof) {
      const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
      headers.set('X-CodeAtlas-Origin-Proof', proof)
      response = await globalThis.fetch(input, { ...init, headers, redirect: 'error' })
    } else {
      response = await globalThis.fetch(input, init)
    }
  } catch (cause) {
    if (signal?.aborted || (cause instanceof Error && cause.name === 'AbortError')) throw cause
    setUnreachable(true)
    throw new ServerUnreachableError(cause)
  }
  // Dev and reverse proxies reply with a plain-text or HTML gateway error.
  // RFC 7807 responses, including upstream AI errors, came from CodeAtlas.
  if ([502, 503, 504].includes(response.status) && !response.headers.get('content-type')?.includes('json')) {
    setUnreachable(true)
    throw new ServerUnreachableError()
  }
  setUnreachable(false)
  return response
}
