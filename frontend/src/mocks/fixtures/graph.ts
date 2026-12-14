import type { Schema } from '@/api/types'

import {
  EDGES,
  ENDPOINTS,
  EXTERNALS,
  FILES,
  SHORT_COMMIT,
  SYMBOLS,
  fileById,
  nodeLabel,
  nodePath,
} from './base'
import { architectureResponse } from './insights'

const CONF_RANK: Record<Schema<'Confidence'>, number> = { confirmed: 2, inferred: 1, unresolved: 0 }
const FILE_PAGERANK: Record<number, number> = {
  1: 0.071, 2: 0.112, 3: 0.164, 4: 0.198, 5: 0.143, 6: 0.031, 7: 0.084, 8: 0.046,
}

function metrics(id: string): Schema<'NodeMetrics'> {
  const [kind, raw] = id.split(':') as [string, string]
  const n = Number(raw)
  const inDeg = EDGES.filter((e) => e.dst === id).length
  const outDeg = EDGES.filter((e) => e.src === id).length
  const pagerank =
    kind === 'file'
      ? (FILE_PAGERANK[n] ?? 0.01)
      : kind === 'symbol'
        ? (SYMBOLS.find((s) => s.id === n)?.pagerank ?? 0.01)
        : 0.02
  return {
    pagerank,
    betweenness: kind === 'external' ? 0 : Number((pagerank * 0.6).toFixed(3)),
    in_degree: inDeg,
    out_degree: outDeg,
    scc_id: null,
  }
}

function node(id: string): Schema<'GraphNode'> {
  const [kind, raw] = id.split(':') as ['file' | 'symbol' | 'external', string]
  const n = Number(raw)
  const sym = kind === 'symbol' ? SYMBOLS.find((s) => s.id === n) : undefined
  const file = kind === 'file' ? fileById(n) : sym ? fileById(sym.fileId) : undefined
  return {
    id,
    kind,
    label: nodeLabel(id),
    parent: file ? `package:${file.path.split('/').slice(0, -1).join('/')}` : null,
    path: nodePath(id),
    language: file?.language ?? null,
    symbol_kind: sym?.kind ?? null,
    start_line: sym?.start ?? null,
    is_test: file?.isTest ?? false,
    is_entry_point: id === 'file:1' || id === 'symbol:1',
    metrics: metrics(id),
    unresolved_out: EDGES.filter((e) => e.src === id && e.confidence === 'unresolved').length,
  }
}

function edge(e: (typeof EDGES)[number]): Schema<'GraphEdge'> {
  return {
    id: `e${e.id}`,
    source: e.src,
    target: e.dst ?? e.src,
    type: e.type,
    confidence: e.confidence,
    count: 1,
    confidence_counts: {
      confirmed: e.confidence === 'confirmed' ? 1 : 0,
      inferred: e.confidence === 'inferred' ? 1 : 0,
      unresolved: e.confidence === 'unresolved' ? 1 : 0,
    },
    line: e.line,
  }
}

function container(id: string, kind: 'package' | 'subsystem' | 'layer', label: string, path: string | null, parent: string | null): Schema<'GraphNode'> {
  return {
    id, kind, label, path, parent, language: null, symbol_kind: null, start_line: null, is_test: false,
    is_entry_point: false, metrics: { pagerank: null, betweenness: null, in_degree: null, out_degree: null, scc_id: null },
    unresolved_out: 0,
  }
}

export function graphResponse(params: {
  view: Schema<'GraphResponse'>['view']
  focus: string | null
  depth: number
  minConfidence: Schema<'Confidence'>
  maxNodes: number
  direction?: string
  nodeTypes?: string[]
  edgeTypes?: string[]
  groupDepth?: number
}): Schema<'GraphResponse'> {
  const symbolView = params.view === 'symbol'
  const architecture = params.view === 'architecture' ? regroup(architectureResponse(false), params.groupDepth) : null
  const packageView = params.view === 'package'
  const base = symbolView ? SYMBOLS.map(({ id }) => node('symbol:' + id)) :
    [...FILES.map(({ id }) => node('file:' + id)), ...EXTERNALS.map(({ id }) => node('external:' + id))]
  const groups = new Map<string, Schema<'GraphNode'>>()
  for (const layer of architecture?.layers ?? []) {
    const id = 'layer:' + layer.name
    groups.set(id, container(id, 'layer', layer.name, null, null))
  }
  for (const system of architecture?.subsystems ?? []) {
    groups.set(system.id, container(system.id, 'subsystem', system.name, system.path, 'layer:' + system.layer))
  }
  for (const item of base) {
    if (architecture) {
      const system = architecture.subsystems.find((group) => item.path?.startsWith(group.path + '/'))
      item.parent = system?.id ?? null
    } else if (packageView && item.parent) {
      const path = item.parent.slice('package:'.length)
      groups.set(item.parent, container(item.parent, 'package', path.split('/').at(-1) || '(root)', path, null))
    } else {
      item.parent = null
    }
  }
  const nodes = new Map([...groups.values(), ...base].map((item) => [item.id, item]))
  const relationships = EDGES.filter((item) =>
    item.dst !== null && item.src !== item.dst && CONF_RANK[item.confidence] >= CONF_RANK[params.minConfidence] &&
    nodes.has(item.src) && nodes.has(item.dst) && (!params.edgeTypes?.length || params.edgeTypes.includes(item.type)),
  ).map(edge)
  const scope = new Set<string>()
  function includeParents(id: string) {
    const parent = nodes.get(id)?.parent
    if (parent && !scope.has(parent)) { scope.add(parent); includeParents(parent) }
  }
  if (params.focus) {
    scope.add(params.focus)
    const group = nodes.get(params.focus)
    if (group && ['subsystem', 'layer', 'package'].includes(group.kind)) {
      for (const item of nodes.values()) {
        if (item.parent === group.id || (item.parent && nodes.get(item.parent)?.parent === group.id)) scope.add(item.id)
      }
    }
    for (let d = 0; d < params.depth; d++) {
      const previous = new Set(scope)
      for (const relation of relationships) {
        if (params.direction !== 'in' && previous.has(relation.source)) scope.add(relation.target)
        if (params.direction !== 'out' && previous.has(relation.target)) scope.add(relation.source)
      }
    }
    for (const id of scope) includeParents(id)
  } else {
    for (const id of nodes.keys()) scope.add(id)
  }
  const scoped = [...nodes.values()].filter((item) => scope.has(item.id) && (!params.nodeTypes?.length || params.nodeTypes.includes(item.kind)))
  const ids = new Set(scoped.map((item) => item.id))
  const kept = new Set(scoped.slice(0, params.maxNodes).map((item) => item.id))
  const edges = relationships.filter((item) => ids.has(item.source) && ids.has(item.target))
  return {
    view: params.view, focus: params.focus, depth: params.depth,
    nodes: scoped.filter((item) => kept.has(item.id)),
    edges: edges.filter((item) => kept.has(item.source) && kept.has(item.target)),
    truncated: scoped.length > params.maxNodes, total_nodes: scoped.length, total_edges: edges.length, commit: SHORT_COMMIT,
  }
}

/** Mirror the backend's `group_depth`: subsystems are directory prefixes that many levels deep. */
function regroup(arch: Schema<'ArchitectureResponse'>, depth?: number): Schema<'ArchitectureResponse'> {
  if (!depth) return arch
  const merged = new Map<string, Schema<'Subsystem'>>()
  for (const system of [...arch.subsystems].sort((a, b) => b.pagerank - a.pagerank)) {
    const path = system.path.split('/').slice(0, depth).join('/')
    const id = 'subsystem:' + path
    const current = merged.get(id)
    if (current) {
      current.files += system.files
      current.loc += system.loc
      current.pagerank += system.pagerank
    } else {
      merged.set(id, { ...system, id, name: path.split('/').at(-1) ?? path, path, depends_on: [] })
    }
  }
  const subsystems = [...merged.values()]
  const layers = arch.layers
    .map((layer) => ({ ...layer, subsystems: subsystems.filter((system) => system.layer === layer.name).map((system) => system.id) }))
    .filter((layer) => layer.subsystems.length > 0)
  return { ...arch, group_depth: depth, subsystems, layers }
}

function pathEdge(e: (typeof EDGES)[number]): Schema<'PathEdge'> {
  return {
    source: e.src,
    target: e.dst ?? e.src,
    source_label: nodeLabel(e.src),
    target_label: e.dst ? nodeLabel(e.dst) : e.dstName,
    type: e.type,
    confidence: e.confidence,
    path: fileById(e.originFileId).path,
    line: e.line,
  }
}

const STATIC_NOTE = 'Static call graph — not a runtime trace.'

const UNRESOLVED: Schema<'UnresolvedAtNode'>[] = [
  { node: 'symbol:7', label: 'list_tasks', count: 1, examples: ['self.session.query'] },
]

export function callPaths(from: string, to: string, depth = 6, confidence: Schema<'Confidence'> = 'inferred'): Schema<'CallPathsResponse'> {
  const e1 = EDGES.find((e) => e.id === 12)!
  const e2 = EDGES.find((e) => e.id === 15)!
  const found = from === 'symbol:3' && to === 'symbol:10' && depth >= 2 && confidence !== 'confirmed'
  return {
    source: from,
    target: to,
    paths: found
      ? [{ edges: [pathEdge(e1), pathEdge(e2)], confidence: 'inferred', length: 2 }]
      : [],
    unresolved: found ? [] : UNRESOLVED,
    note: STATIC_NOTE,
  }
}

export function callGraph(entry: string, depth: number, confidence: Schema<'Confidence'> = 'inferred', maxNodes = 300): Schema<'CallGraphResponse'> {
  const calls = EDGES.filter((e) => e.type === 'calls' && e.dst !== null && CONF_RANK[e.confidence] >= CONF_RANK[confidence])
  const seen = new Set([entry])
  let frontier = [entry]
  const used: typeof calls = []
  for (let d = 0; d < depth && frontier.length; d++) {
    const next: string[] = []
    for (const e of calls.filter((c) => frontier.includes(c.src))) {
      used.push(e)
      if (!seen.has(e.dst!)) {
        seen.add(e.dst!)
        next.push(e.dst!)
      }
    }
    frontier = next
  }
  const keep = new Set([...seen].slice(0, maxNodes))
  return {
    entry,
    depth,
    nodes: [...keep].map(node),
    edges: used.filter((item) => keep.has(item.src) && keep.has(item.dst!)).map(edge),
    truncated: keep.size < seen.size,
    unresolved: UNRESOLVED.filter((u) => seen.has(u.node)),
    note: STATIC_NOTE,
  }
}

function ranked(ids: string[], value: (id: string) => number, limit: number) {
  return ids
    .map((id) => ({ id, label: nodeLabel(id), path: nodePath(id), value: value(id) }))
    .sort((a, b) => b.value - a.value)
    .slice(0, limit)
}

export function metricsResponse(limit: number): Schema<'MetricsResponse'> {
  const files = FILES.filter((f) => f.tier !== 'basic').map((f) => `file:${f.id}`)
  const symbols = SYMBOLS.map((s) => `symbol:${s.id}`)
  const m = (id: string) => metrics(id)
  return {
    file_pagerank: ranked(files, (id) => m(id).pagerank ?? 0, limit),
    symbol_pagerank: ranked(symbols, (id) => m(id).pagerank ?? 0, limit),
    file_betweenness: ranked(files, (id) => m(id).betweenness ?? 0, limit),
    symbol_betweenness: ranked(symbols, (id) => m(id).betweenness ?? 0, limit),
    betweenness_sampled: false,
    in_degree: ranked([...files, ...symbols], (id) => m(id).in_degree ?? 0, limit),
    out_degree: ranked([...files, ...symbols], (id) => m(id).out_degree ?? 0, limit),
    file_cycles: [],
    symbol_cycles: [],
    condensation_depth: 4,
    node_count: files.length + symbols.length + EXTERNALS.length,
    edge_count: EDGES.length,
    edge_confidence_counts: {
      confirmed: EDGES.filter((e) => e.confidence === 'confirmed').length,
      inferred: EDGES.filter((e) => e.confidence === 'inferred').length,
      unresolved: EDGES.filter((e) => e.confidence === 'unresolved').length,
    },
  }
}

export function impactResponse(
  target: string,
  depth: number,
  selected: Schema<'EdgeType'>[] = [],
  confidence: Schema<'Confidence'> = 'inferred',
  maxNodes = 300,
): Schema<'ImpactResponse'> {
  const types: Schema<'EdgeType'>[] = selected.length ? selected : ['imports', 'calls', 'inherits', 'implements', 'references']
  const eligible = EDGES.filter((item) => types.includes(item.type) && CONF_RANK[item.confidence] >= CONF_RANK[confidence])
  const direct: Schema<'ImpactedNode'>[] = []
  const transitive: Schema<'ImpactedNode'>[] = []
  const targetSymbol = SYMBOLS.find((item) => 'symbol:' + item.id === target)
  const start = [target, ...(targetSymbol ? ['file:' + targetSymbol.fileId] : [])]
  const visited = new Set(start)
  const queue: { id: string; path: typeof EDGES }[] = start.map((id) => ({ id, path: [] }))
  let truncated = false
  for (const current of queue) {
    if (current.path.length === depth) continue
    for (const item of eligible) {
      if (item.dst !== current.id || visited.has(item.src)) continue
      visited.add(item.src)
      if (queue.length - start.length >= maxNodes) { truncated = true; continue }
      const path = [item, ...current.path]
      const weakest = path.reduce<Schema<'Confidence'>>((minimum, relation) => CONF_RANK[relation.confidence] < CONF_RANK[minimum] ? relation.confidence : minimum, 'confirmed')
      const graphNode = node(item.src)
      const result: Schema<'ImpactedNode'> = {
        id: item.src, label: graphNode.label, path: graphNode.path, kind: graphNode.kind,
        path_edges: path.map(pathEdge), path_confidence: weakest, depth: path.length,
        reason: path.map((relation) => `${relation.type} ${nodeLabel(relation.dst!)}`).join(' which '),
        score: (weakest === 'confirmed' ? 1 : weakest === 'inferred' ? 0.65 : 0.3) * (0.7 ** (path.length - 1)),
        is_test: graphNode.is_test,
      }
      ;(path.length === 1 ? direct : transitive).push(result)
      queue.push({ id: item.src, path })
    }
  }
  const dependents = [...direct, ...transitive]
  const modules = new Map<string, Schema<'ModuleGroup'>>()
  for (const item of dependents) {
    if (!item.path) continue
    const name = item.path.split('/').slice(0, -1).join('/') || '(root)'
    const group = modules.get(name) ?? { name, node_ids: [], max_score: 0 }
    group.node_ids.push(item.id)
    group.max_score = Math.max(group.max_score, item.score)
    modules.set(name, group)
  }
  const endpoints = ENDPOINTS.flatMap((endpoint): Schema<'AffectedEndpoint'>[] => {
    const handler = `symbol:${endpoint.handlerId}`
    const match = dependents.find((item) => item.id === handler || item.id === `file:${endpoint.fileId}`)
    return match ? [{
      endpoint_id: endpoint.id, method: endpoint.method, path: endpoint.path, framework: endpoint.framework,
      handler, handler_label: nodeLabel(handler), file: fileById(endpoint.fileId).path, line: endpoint.line, depth: match.depth,
    }] : []
  })
  const targetPath = nodePath(target)
  return {
    target: { id: target, label: nodeLabel(target), kind: target.split(':')[0]!, path: targetPath },
    depth, edge_types: types, min_confidence: confidence, direct, transitive,
    related_modules: [...modules.values()], affected_endpoints: endpoints,
    related_tests: dependents.filter((item) => item.is_test && item.path != null).map((item) => ({
      path: item.path!, covers: targetPath ? [targetPath] : [], confidence: item.path_confidence,
    })),
    cochange: target === 'file:4' ? [
      { path: 'backend/taskboard/services/tasks.py', support: 9, confidence: 0.64, in_dependency_set: dependents.some((item) => item.id === 'file:3') },
      { path: 'web/src/api.ts', support: 4, confidence: 0.29, in_dependency_set: false },
    ] : [],
    cycle_warning: null, truncated,
    limits_note: 'Potential impact from static analysis. Dynamic dispatch, reflection, configuration and runtime wiring are not visible; inferred edges may be wrong.',
    commit: SHORT_COMMIT,
  }
}
