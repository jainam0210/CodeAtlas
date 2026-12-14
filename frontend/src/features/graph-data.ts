import type { Schema } from '@/api/types'

export type Node = Schema<'GraphNode'>
export type Edge = Schema<'GraphEdge'>
export type GraphSelection = { node: Node } | { edge: Edge; source?: Node; target?: Node }
export type Kind = Node['kind']
export type Relation = Edge['type']
export type Strength = Edge['confidence']

export const CAP = 300
export const MAX_GRAPH_ELEMENTS = 2_000
export const nodeTypes: Kind[] = ['file', 'symbol', 'external', 'package', 'subsystem', 'layer']
export const edgeTypes: Relation[] = ['imports', 'calls', 'inherits', 'implements', 'defines', 'references', 'depends_on', 'tests', 'routes_to']
export const confidences: Strength[] = ['confirmed', 'inferred', 'unresolved']
const confidenceIndex = (strength: Strength) => confidences.indexOf(strength)

export function limitGraph(nodes: Node[], edges: Edge[], nodeType: Kind | '', edgeType: Relation | '', confidence: Strength) {
  const visible = nodeType ? nodes.filter((node) => node.kind === nodeType) : nodes
  const ids = new Set(visible.map((node) => node.id))
  return {
    nodes: visible,
    edges: edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target) &&
      (!edgeType || edge.type === edgeType) && confidenceIndex(edge.confidence) <= confidenceIndex(confidence)),
  }
}

export function capGraph(nodes: Node[], edges: Edge[], highlighted?: ReadonlySet<string>) {
  const orderedNodes = highlighted
    ? [...nodes.filter((node) => highlighted.has(node.id)), ...nodes.filter((node) => !highlighted.has(node.id))]
    : nodes
  const visibleNodes = orderedNodes.slice(0, CAP)
  const nodeIds = new Set(visibleNodes.map((node) => node.id))
  const visibleEdges: Edge[] = []
  const edgeBudget = MAX_GRAPH_ELEMENTS - visibleNodes.length
  let capped = nodes.length > visibleNodes.length
  function collect(onlyHighlighted: boolean) {
    for (const edge of edges) {
      if (highlighted && highlighted.has(edge.id) !== onlyHighlighted) continue
      if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target)) continue
      if (visibleEdges.length === edgeBudget) {
        capped = true
        break
      }
      visibleEdges.push(edge)
    }
  }
  if (highlighted) collect(true)
  if (visibleEdges.length < edgeBudget || !capped) collect(false)
  return { nodes: visibleNodes, edges: visibleEdges, capped }
}

export function impactGraph(response?: Schema<'ImpactResponse'>) {
  const nodes = new Map<string, Node>()
  const edges = new Map<string, Edge>()
  const paths = new Map<string, Set<string>>()
  function addNode(id: string, label: string, path: string | null, test = false) {
    const prefix = id.split(':')[0]
    if (nodes.has(id) || (prefix !== 'file' && prefix !== 'symbol' && prefix !== 'external' && prefix !== 'subsystem' && prefix !== 'package' && prefix !== 'layer')) return
    nodes.set(id, { id, kind: prefix, label, parent: null, path, language: null, symbol_kind: null, start_line: null, is_test: test, is_entry_point: false, metrics: { pagerank: null, betweenness: null, in_degree: null, out_degree: null, scc_id: null }, unresolved_out: 0 })
  }
  if (response) {
    addNode(response.target.id, response.target.label, response.target.path)
    for (const dependent of [...response.direct, ...response.transitive]) {
      addNode(dependent.id, dependent.label, dependent.path, dependent.is_test)
    }
    for (const dependent of [...response.direct, ...response.transitive]) {
      const highlighted = new Set([response.target.id, dependent.id])
      for (const edge of dependent.path_edges) {
        addNode(edge.source, edge.source_label, edge.path)
        addNode(edge.target, edge.target_label, null)
        const id = JSON.stringify([edge.source, edge.target, edge.type, edge.confidence, edge.line])
        edges.set(id, { id, source: edge.source, target: edge.target, type: edge.type, confidence: edge.confidence, line: edge.line, count: 1,
          confidence_counts: { confirmed: Number(edge.confidence === 'confirmed'), inferred: Number(edge.confidence === 'inferred'), unresolved: Number(edge.confidence === 'unresolved') },
        })
        highlighted.add(edge.source)
        highlighted.add(edge.target)
        highlighted.add(id)
      }
      paths.set(dependent.id, highlighted)
    }
  }
  return { nodes: [...nodes.values()], edges: [...edges.values()], paths }
}


export type GraphCanvasProps = {
  nodes: Node[]; edges: Edge[]; layout: 'fcose' | 'dagre'; term?: string; highlighted?: ReadonlySet<string>;
  select?: (selection: GraphSelection) => void; expand?: (id: string) => void;
}

