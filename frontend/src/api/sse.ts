/**
 * Minimal server-sent-events reader over fetch (EventSource cannot POST or send
 * credentials with custom options). Each SSE message's `data` is one JSON event whose
 * `type` field equals the SSE event name.
 */
import { ApiError } from './client'
import type { Problem } from './types'

export interface SseOptions {
  method?: 'GET' | 'POST'
  body?: unknown
  signal?: AbortSignal
}

export async function* streamEvents<T extends { type: string }>(
  url: string,
  { method = 'GET', body, signal }: SseOptions = {},
): AsyncGenerator<T> {
  const response = await fetch(url, {
    method,
    credentials: 'same-origin',
    headers: {
      Accept: 'text/event-stream',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })
  if (!response.ok || response.body === null) {
    let problem: Problem
    try {
      problem = (await response.json()) as Problem
    } catch {
      problem = {
        type: 'about:blank',
        title: 'Stream failed',
        status: response.status,
        detail: `The event stream could not be opened (HTTP ${response.status}).`,
        instance: null,
      }
    }
    throw new ApiError(problem)
  }
  yield* parseSse<T>(response.body, signal)
}

export async function* parseSse<T>(
  stream: ReadableStream<Uint8Array>,
  signal?: AbortSignal,
): AsyncGenerator<T> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      if (signal?.aborted) break
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary: number
      while ((boundary = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const data = block
          .split('\n')
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).replace(/^ /, ''))
          .join('\n')
        if (data) yield JSON.parse(data) as T
      }
    }
  } finally {
    reader.releaseLock()
  }
}
