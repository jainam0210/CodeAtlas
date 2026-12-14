import { describe, expect, it } from 'vitest'
import { parseSse } from './sse'

describe('SSE transport', () => {
  it('parses split CRLF, multibyte UTF-8, multiple data lines, and heartbeat comments', async () => {
    const contents = ': ping\r\nevent: delta\r\ndata: {"type":"delta",\r\ndata: "text":"→"}\r\n\r\nevent: done\ndata: {"type":"done"}\n\n'
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const byte of new TextEncoder().encode(contents)) controller.enqueue(new Uint8Array([byte]))
        controller.close()
      },
    })
    const actual = []
    for await (const event of parseSse(stream)) actual.push(event)
    expect(actual).toEqual([{ type: 'delta', text: '→' }, { type: 'done' }])
  })

  it('cancels the underlying reader when the consumer stops', async () => {
    let cancelled = false
    const stream = new ReadableStream<Uint8Array>({
      start(controller) { controller.enqueue(new TextEncoder().encode('data: {"type":"done"}\n\n')) },
      cancel() { cancelled = true },
    })
    for await (const event of parseSse(stream)) {
      expect(event).toEqual({ type: 'done' })
      break
    }
    expect(cancelled).toBe(true)
    expect(stream.locked).toBe(false)
  })
})
