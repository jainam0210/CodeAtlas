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

export async function fetchApi(input: RequestInfo | URL, init?: RequestInit) {
  const signal = init?.signal ?? (input instanceof Request ? input.signal : undefined)
  let response: Response
  try {
    response = await globalThis.fetch(input, init)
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
