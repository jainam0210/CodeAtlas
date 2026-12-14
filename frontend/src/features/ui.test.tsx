import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Citations, Markdown } from './ui'
import { graphResponse, impactResponse } from '@/mocks/fixtures/graph'
import { capGraph, CAP, impactGraph, limitGraph, MAX_GRAPH_ELEMENTS } from './graph-data'

describe('untrusted text and citations', () => {
  it('disables raw HTML, images, and non-HTTP links', () => {
    const { container } = render(<Markdown>{[
      '<img src=x onerror=alert(1)>', '<script>alert(1)</script>',
      '[unsafe](javascript:alert%281%29) [relative](/api/repos) [safe](https://example.test/docs)',
      '![embedded image](https://example.test/image.png)', '`<b>literal</b>`',
    ].join('\n\n')}</Markdown>)
    expect(container.querySelector('img, script, b')).toBeNull()
    expect(screen.getByText('<b>literal</b>')).toBeInTheDocument()
    expect(screen.getAllByRole('link')).toHaveLength(1)
    expect(screen.getByRole('link', { name: 'safe' })).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByRole('link', { name: 'safe' })).toHaveAttribute('href', 'https://example.test/docs')
  })

  it('opens the full cited range', async () => {
    const open = vi.fn<import('./common').OpenSource>()
    render(<Citations open={open} items={[{ id: 'C1', path: 'src/a.ts', start_line: 4, end_line: 9, symbol: null, commit: 'abc' }]} />)
    await userEvent.click(screen.getByRole('button', { name: /src\/a.ts:4–9/ }))
    expect(open).toHaveBeenCalledWith({ path: 'src/a.ts', start: 4, end: 9 })
  })
})

describe('graph views', () => {
  it('applies confidence and edge filters even when the server returns extra relationships', () => {
    const graph = graphResponse({ view: 'symbol', focus: null, depth: 1, minConfidence: 'unresolved', maxNodes: 300 })
    const scoped = limitGraph(graph.nodes, graph.edges, 'symbol', 'calls', 'confirmed')
    expect(scoped.edges.length).toBeGreaterThan(0)
    expect(scoped.edges.every((edge) => edge.confidence === 'confirmed' && edge.type === 'calls')).toBe(true)
  })

  it('highlights the actual shortest path of a ranked dependent', () => {
    const result = impactResponse('file:4', 5)
    const graph = impactGraph(result)
    const direct = result.direct.find((item) => item.id === 'file:3')!
    const selected = graph.paths.get(direct.id)
    expect(selected?.has('file:4')).toBe(true)
    expect(selected?.has('file:3')).toBe(true)
    expect(graph.edges.filter((edge) => selected?.has(edge.id))).toMatchObject([{ source: 'file:3', target: 'file:4', confidence: 'confirmed' }])
    expect(impactResponse('file:8', 5).direct).toEqual([])
  })

  it('caps a dense graph before layout and keeps selected impact paths inside the cap', () => {
    const impact = impactGraph(impactResponse('file:4', 5))
    const [first, second] = impact.nodes
    const sampleEdge = impact.edges[0]!
    const nodes = Array.from({ length: CAP + 10 }, (_, index) => ({ ...first!, id: `file:${index}` }))
    nodes.push({ ...second!, id: 'file:9000' })
    const edges = Array.from({ length: MAX_GRAPH_ELEMENTS + 100 }, (_, index) => ({ ...sampleEdge, id: `edge:${index}`, source: 'file:0', target: 'file:1' }))
    edges.push({ ...sampleEdge, id: 'selected-edge', source: 'file:9000', target: 'file:1' })
    edges.push({ ...sampleEdge, id: 'orphan-edge', source: 'file:9001', target: 'file:1' })
    const visible = capGraph(nodes, edges, new Set(['file:9000', 'file:1', 'selected-edge', 'orphan-edge']))
    expect(visible.capped).toBe(true)
    expect(visible.nodes.length).toBe(CAP)
    expect(visible.nodes.length + visible.edges.length).toBe(MAX_GRAPH_ELEMENTS)
    expect(visible.edges.some((edge) => edge.id === 'selected-edge')).toBe(true)
    const ids = new Set(visible.nodes.map((node) => node.id))
    expect(visible.edges.every((edge) => ids.has(edge.source) && ids.has(edge.target))).toBe(true)
  })
})
