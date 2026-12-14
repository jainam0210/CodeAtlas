import cytoscape from 'cytoscape'
import type { Core, ElementDefinition } from 'cytoscape'
import dagre from 'cytoscape-dagre'
import fcose from 'cytoscape-fcose'
import { Download, Maximize2, Minus, Plus } from 'lucide-react'
import { useEffect, useMemo, useRef } from 'react'

import { download } from './common'
import type { Edge, GraphCanvasProps, Node } from './graph-data'
import { Confidence, Legend } from './ui'

cytoscape.use(fcose)
cytoscape.use(dagre)

export default function GraphCanvas({ nodes, edges, layout, term, highlighted, select, expand }: GraphCanvasProps) {
  const host = useRef<HTMLDivElement>(null)
  const cy = useRef<Core | null>(null)
  const handlers = useRef({ select, expand })
  useEffect(() => { handlers.current = { select, expand } }, [select, expand])
  const elements = useMemo(() => {
    const ids = new Set(nodes.map((n) => n.id))
    const result: ElementDefinition[] = nodes.map((node) => ({
      data: { ...node, ...(node.parent && ids.has(node.parent) && node.parent !== node.id ? { parent: node.parent } : { parent: undefined }) },
    }))
    result.push(...edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target)).map((edge) => ({ data: { ...edge } })))
    return result
  }, [nodes, edges])

  useEffect(() => {
    if (!host.current) return
    const surface = host.current
    const token = (name: string) => getComputedStyle(surface).getPropertyValue(name).trim()
    const graph = cytoscape({
      container: surface, elements, minZoom: 0.18, maxZoom: 3,
      style: [
        { selector: 'node', style: {
          shape: 'roundrectangle', width: 126, height: 34, label: 'data(label)', 'font-size': 10, 'font-family': 'monospace',
          'background-color': token('--graph-node'), color: token('--ink'), 'border-color': token('--graph-border'), 'border-width': 1,
          'text-wrap': 'ellipsis', 'text-max-width': '114px', 'text-valign': 'center', 'text-halign': 'center',
        } },
        { selector: ':parent', style: {
          'background-opacity': 0.22, 'border-width': 1, 'border-style': 'dashed', 'text-valign': 'top', 'text-margin-y': -6, padding: '18px',
        } },
        { selector: 'node[kind = "external"]', style: { 'border-style': 'dotted' } },
        { selector: 'edge', style: {
          width: 1.4, 'curve-style': 'bezier', 'line-color': token('--graph-edge'), 'target-arrow-color': token('--graph-edge'),
          'target-arrow-shape': 'triangle', 'arrow-scale': 0.8,
        } },
        { selector: 'edge[confidence = "inferred"]', style: { 'line-style': 'dashed' } },
        { selector: 'edge[confidence = "unresolved"]', style: { 'line-style': 'dotted', 'line-color': '#e3747c', 'target-arrow-color': '#e3747c' } },
        { selector: 'node:selected, node.highlighted', style: { 'border-color': token('--accent'), 'border-width': 2.5 } },
        { selector: 'edge:selected, edge.highlighted', style: { width: 3, 'line-color': token('--accent'), 'target-arrow-color': token('--accent') } },
        { selector: '.dimmed', style: { opacity: 0.23 } },
      ],
    })
    cy.current = graph
    if (elements.length) {
      graph.layout(layout === 'fcose'
        ? { name: 'fcose', animate: false, padding: 34, idealEdgeLength: 125, nodeSeparation: 90 } as cytoscape.LayoutOptions
        : { name: 'dagre', animate: false, padding: 34, rankDir: 'LR', nodeSep: 32, rankSep: 75 } as cytoscape.LayoutOptions).run()
    }
    graph.on('tap', 'node', (event) => handlers.current.select?.({ node: event.target.data() as Node }))
    graph.on('dbltap', 'node', (event) => handlers.current.expand?.(event.target.id()))
    graph.on('tap', 'edge', (event) => {
      const edge = event.target as cytoscape.EdgeSingular
      handlers.current.select?.({ edge: edge.data() as Edge, source: edge.source().data() as Node, target: edge.target().data() as Node })
    })
    let width = surface.clientWidth
    let height = surface.clientHeight
    const observer = new ResizeObserver(() => {
      if (width === surface.clientWidth && height === surface.clientHeight) return
      width = surface.clientWidth
      height = surface.clientHeight
      graph.resize()
    })
    observer.observe(surface)
    const themeObserver = new MutationObserver(() => {
      graph.style().selector('node').style({ color: token('--ink'), 'background-color': token('--graph-node') }).update()
    })
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => { observer.disconnect(); themeObserver.disconnect(); graph.destroy(); cy.current = null }
  }, [elements, layout])

  useEffect(() => {
    const graph = cy.current
    if (!graph || !elements.length) return
    const query = term?.trim().toLowerCase()
    graph.batch(() => {
      graph.elements().removeClass('dimmed highlighted')
      if (highlighted) graph.elements().forEach((element) => {
        element.addClass(highlighted.has(element.id()) ? 'highlighted' : 'dimmed')
      })
      if (query) {
        graph.nodes().forEach((node) => {
          const match = String(node.data('label')).toLowerCase().includes(query) || String(node.data('path') ?? '').toLowerCase().includes(query)
          node.addClass(match ? 'highlighted' : 'dimmed')
        })
      }
    })
  }, [term, highlighted, elements])

  function zoom(multiplier: number) {
    const graph = cy.current
    if (graph) graph.zoom({ level: graph.zoom() * multiplier, renderedPosition: { x: graph.width() / 2, y: graph.height() / 2 } })
  }

  return <div className="flow graph-component">
    <div className="graph-frame">
      <section ref={host} className="graph-canvas" aria-label="Interactive relationship graph" />
      {nodes.length === 0 && <div className="graph-empty">No nodes match this view.</div>}
      <div className="graph-controls">
        <button className="icon-btn" title="Zoom in" aria-label="Zoom in" onClick={() => zoom(1.2)}><Plus size={17} /></button>
        <button className="icon-btn" title="Zoom out" aria-label="Zoom out" onClick={() => zoom(1 / 1.2)}><Minus size={17} /></button>
        <button className="icon-btn" title="Fit graph" aria-label="Fit graph" onClick={() => cy.current?.fit(undefined, 38)}><Maximize2 size={15} /></button>
        <button className="icon-btn" title="Export PNG" aria-label="Export PNG" disabled={!nodes.length} onClick={() => {
          const graph = cy.current
          if (graph) download(graph.png({ output: 'blob', bg: getComputedStyle(host.current!).getPropertyValue('--surface').trim(), full: true, maxWidth: 2400, maxHeight: 2400 }), 'codeatlas-graph.png')
        }}><Download size={15} /></button>
      </div>
      <div className="graph-count mono">{nodes.length} nodes · {edges.length} edges</div>
    </div>
    <div className="graph-foot"><Legend />{expand && <span>Double-click a node to expand its neighbourhood</span>}</div>
    {(select || expand) && nodes.length > 0 && <details className="graph-node-list"><summary>Browse nodes and edges</summary><ul className="rows">{nodes.filter((node) => !term || [node.label, node.path].some((value) => value?.toLowerCase().includes(term.trim().toLowerCase()))).map((node) => <li key={node.id}><button className="text-link mono" onClick={() => { select?.({ node }); const item = cy.current?.getElementById(node.id); if (item) { cy.current?.elements().unselect(); item.select(); cy.current?.center(item) } }}>{node.label}</button>{expand && <button className="btn" onClick={() => expand(node.id)}>Expand</button>}</li>)}</ul>
      {select && edges.length > 0 && <ul className="rows">{edges.map((edge) => {
        const source = nodes.find((node) => node.id === edge.source)
        const target = nodes.find((node) => node.id === edge.target)
        return <li key={edge.id}><button className="text-link mono" onClick={() => select({ edge, source, target })}>{source?.label ?? edge.source} → {target?.label ?? edge.target}</button><Confidence value={edge.confidence} /></li>
      })}</ul>}
    </details>}
  </div>
}

