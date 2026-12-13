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

export function graphResponse(params: {
  view: Schema<'GraphResponse'>['view']
  focus: string | null
  depth: number
  minConfidence: Schema<'Confidence'>
  maxNodes: number
}): Schema<'GraphResponse'> {
  const fileView = params.view === 'file' || params.view === 'package'
  const candidates = EDGES.filter((e) => {
    if (e.dst === null || e.src === e.dst) return false
    if (CONF_RANK[e.confidence] < CONF_RANK[params.minConfidence]) return false
    return fileView ? e.src.startsWith('file:') : e.src.startsWith('symbol:')
  })
  let edges = candidates
  if (params.focus) {
    const keep = new Set([params.focus])
    for (let d = 0; d < params.depth; d++) {
      for (const e of candidates) {
        if (keep.has(e.src) || keep.has(e.dst!)) {
          keep.add(e.src)
          keep.add(e.dst!)
        }
      }
    }
    edges = candidates.filter((e) => keep.has(e.src) && keep.has(e.dst!))
  }
  const ids = [...new Set(edges.flatMap((e) => [e.src, e.dst!]))]
  const truncated = ids.length > params.maxNodes
  const kept = new Set(ids.slice(0, params.maxNodes))
  const nodes = ids.filter((id) => kept.has(id)).map(node)
  if (params.view === 'package') {
    const packages = [...new Set(nodes.map((n) => n.parent).filter((p): p is string => !!p))]
    for (const p of packages) {
      nodes.push({
        ...node('file:1'),
        id: p,
        kind: 'package',
        label: p.slice('package:'.length) || '(root)',
        parent: null,
        path: p.slice('package:'.length),
        language: null,
        is_entry_point: false,
        metrics: { pagerank: null, betweenness: null, in_degree: null, out_degree: null, scc_id: null },
        unresolved_out: 0,
      })
    }
  }
  return {
    view: params.view,
    focus: params.focus,
    depth: params.depth,
    nodes,
    edges: edges.filter((e) => kept.has(e.src) && kept.has(e.dst!)).map(edge),
    truncated,
    total_nodes: ids.length,
    total_edges: edges.length,
    commit: SHORT_COMMIT,
  }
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

export function callPaths(from: string, to: string): Schema<'CallPathsResponse'> {
  const e1 = EDGES.find((e) => e.id === 12)!
  const e2 = EDGES.find((e) => e.id === 15)!
  const found = from === 'symbol:3' && to === 'symbol:10'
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

export function callGraph(entry: string, depth: number): Schema<'CallGraphResponse'> {
  const calls = EDGES.filter((e) => e.type === 'calls' && e.dst !== null)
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
  return {
    entry,
    depth,
    nodes: [...seen].map(node),
    edges: used.map(edge),
    truncated: false,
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

export function impactResponse(target: string, depth: number): Schema<'ImpactResponse'> {
  const imp = (
    id: string,
    d: number,
    edgeIds: number[],
    reason: string,
    score: number,
  ): Schema<'ImpactedNode'> => {
    const pathEdges = edgeIds.map((i) => pathEdge(EDGES.find((e) => e.id === i)!))
    const weakest = pathEdges.reduce<Schema<'Confidence'>>(
      (acc, e) => (CONF_RANK[e.confidence] < CONF_RANK[acc] ? e.confidence : acc),
      'confirmed',
    )
    return {
      id,
      label: nodeLabel(id),
      kind: id.split(':')[0]!,
      path: nodePath(id),
      depth: d,
      path_edges: pathEdges,
      path_confidence: weakest,
      reason,
      score,
      is_test: id === 'file:6' || id === 'symbol:13',
    }
  }
  const direct = [
    imp('file:3', 1, [5], 'imports models.py', 1.0),
    imp('file:5', 1, [6], 'imports models.py', 1.0),
  ]
  const transitive = [
    imp('file:2', 2, [4, 5], 'imports tasks.py which imports models.py', 0.7),
    imp('file:6', 2, [7, 5], 'imports tasks.py which imports models.py', 0.7),
    imp('file:1', 2, [2, 6], 'imports session.py which imports models.py', 0.7),
  ].filter((n) => n.depth <= depth)
  const endpointHits = ENDPOINTS.map((ep) => ({
    endpoint_id: ep.id,
    method: ep.method,
    path: ep.path,
    framework: ep.framework,
    handler: `symbol:${ep.handlerId}`,
    handler_label: nodeLabel(`symbol:${ep.handlerId}`),
    file: fileById(ep.fileId).path,
    line: ep.line,
    depth: 2,
  }))
  return {
    target: { id: target, label: nodeLabel(target), kind: target.split(':')[0]!, path: nodePath(target) },
    depth,
    edge_types: ['imports', 'calls', 'inherits', 'implements', 'references'],
    min_confidence: 'inferred',
    direct,
    transitive,
    related_modules: [
      { name: 'backend/taskboard/services', node_ids: ['file:3'], max_score: 1.0 },
      { name: 'backend/taskboard/db', node_ids: ['file:5'], max_score: 1.0 },
      { name: 'backend/taskboard/api', node_ids: ['file:2'], max_score: 0.7 },
    ],
    affected_endpoints: depth >= 2 ? endpointHits : [],
    related_tests: [
      { path: 'backend/tests/test_tasks.py', covers: ['backend/taskboard/services/tasks.py'], confidence: 'inferred' },
    ],
    cochange: [
      { path: 'backend/taskboard/services/tasks.py', support: 9, confidence: 0.64, in_dependency_set: true },
      { path: 'web/src/api.ts', support: 4, confidence: 0.29, in_dependency_set: false },
    ],
    cycle_warning: null,
    truncated: false,
    limits_note:
      'Potential impact from static analysis. Dynamic dispatch, reflection, configuration and ' +
      'runtime wiring are not visible; inferred edges may be wrong.',
    commit: SHORT_COMMIT,
  }
}
