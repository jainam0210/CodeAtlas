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
  let data: string[] = []
  let complete = false
  try {
    for (;;) {
      if (signal?.aborted) return
      const { value, done } = await reader.read()
      complete = done
      buffer += decoder.decode(value, { stream: !done })
      // Keep a trailing CR until the next chunk establishes whether it is CRLF.
      const end = !done && buffer.endsWith('\r') ? buffer.length - 1 : buffer.length
      const lines = buffer.slice(0, end).split(/\r\n|[\r\n]/)
      buffer = (lines.pop() ?? '') + buffer.slice(end)
      for (const line of lines) {
        if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
        if (line === '' && data.length) {
          const json = data.join('\n')
          data = []
          if (json) yield JSON.parse(json) as T
        }
      }
      if (done) return
    }
  } finally {
    if (!complete) await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
