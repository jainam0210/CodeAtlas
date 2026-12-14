import { useQuery } from '@tanstack/react-query'
import { Focus, Layers3, Network, RotateCcw, Search, SlidersHorizontal } from 'lucide-react'
import { lazy, Suspense, useMemo, useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { Schema } from '@/api/types'
import { Confidence, EvidenceLink, FileLink, Legend, Notice, PageTitle, Pane, Pending, QueryState, Section } from './ui'
import { repoParams, words } from './common'
import type { InspectSymbol, OpenSource } from './common'
import { CAP, edgeTypes, limitGraph, nodeTypes } from './graph-data'
import type { GraphCanvasProps, GraphSelection, Kind, Node, Relation, Strength } from './graph-data'
import { symbolsQuery } from './queries'
import { Interpretation } from './overview'

const Canvas = lazy(() => import('./graph-canvas'))

export function GraphCanvas(props: GraphCanvasProps) {
  return <Suspense fallback={<Pending label="Loading graph renderer…" />}><Canvas {...props} /></Suspense>
}

export function GraphDetails({ selection, open, inspect, impact }: { selection: GraphSelection; open: OpenSource; inspect: InspectSymbol; impact: (target: string) => void }) {
  if ('edge' in selection) {
    const { edge, source, target } = selection
    return <div className="flow"><h3 className="detail-heading">{words(edge.type)}</h3>
      <Confidence value={edge.confidence} />
      <div className="flow">{[source, target].map((node, index) => node && <div key={index}><p className="muted">{index === 0 ? 'From' : 'To'}</p>{node.path ? <FileLink path={node.path} start={(index === 0 ? edge.line : null) ?? node.start_line ?? undefined} open={open}>{node.label}</FileLink> : <code>{node.label}</code>}</div>)}</div>
      <p>{edge.count} {edge.count === 1 ? 'relationship' : 'relationships'}</p>
      {edge.confidence_counts && <small className="muted">{edge.confidence_counts.confirmed} confirmed · {edge.confidence_counts.inferred} inferred · {edge.confidence_counts.unresolved} unresolved</small>}
    </div>
  }
  const { node } = selection
  return <div className="flow"><span className="pill">{node.kind}</span><h3 className="detail-heading mono">{node.label}</h3>
    {node.path && node.kind !== 'package' && node.kind !== 'subsystem' && node.kind !== 'layer' && <FileLink path={node.path} start={node.start_line ?? undefined} open={open}>Open source</FileLink>}
    {node.path && <code className="muted breakable">{node.path}</code>}
    {node.metrics && <dl className="detail-list"><div><dt>Incoming</dt><dd>{node.metrics.in_degree}</dd></div><div><dt>Outgoing</dt><dd>{node.metrics.out_degree}</dd></div><div><dt>PageRank</dt><dd>{node.metrics.pagerank?.toPrecision(3) ?? '—'}</dd></div></dl>}
    {!!node.unresolved_out && <Notice>{node.unresolved_out} unresolved outgoing relationships</Notice>}
    <div className="actions">
      {node.kind === 'symbol' && <button className="btn" onClick={() => inspect(Number(node.id.split(':')[1]))}>Symbol details</button>}
      {(node.kind === 'file' || node.kind === 'symbol') && <button className="btn" onClick={() => impact(node.id)}>Potential impact</button>}
    </div>
  </div>
}

export function PathEdges({ edges, open }: { edges: Schema<'PathEdge'>[]; open: OpenSource }) {
  return <ol className="path-edges">{edges.map((edge, index) => <li key={index}>
    <div className="mono">{edge.source_label} <span className="muted">→</span> {edge.target_label}</div>
    <div className="actions"><small>{words(edge.type)}</small><Confidence value={edge.confidence} />{edge.path && <FileLink path={edge.path} start={edge.line ?? undefined} open={open} />}</div>
  </li>)}</ol>
}

function CallScope({ id, target, setTarget, depth, confidence, nodes, select, open }: { id: string; target: string; setTarget: (target: string) => void; depth: number; confidence: Strength; nodes: Node[]; select: (selection: GraphSelection) => void; open: OpenSource }) {
  const [symbolTerm, setSymbolTerm] = useState('')
  const [end, setEnd] = useState('')
  const [showPaths, setShowPaths] = useState(false)
  const symbols = useQuery(symbolsQuery(id, symbolTerm))
  const paths = useQuery({
    queryKey: ['data', id, 'callpaths', target, end, depth, confidence],
    enabled: showPaths && !!target && !!end,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/callpaths', { params: { path: repoParams(id), query: { from: target, to: end, max_depth: depth, min_confidence: confidence } }, signal })),
  })
  const options = new Map(nodes.filter((node) => node.kind === 'symbol').map((node) => [node.id, node.label]))
  for (const symbol of symbols.data?.items ?? []) options.set('symbol:' + symbol.id, symbol.qualified_name)
  if (target && !options.has(target)) options.set(target, target)
  if (end && !options.has(end)) options.set(end, end)
  return <div className="flow call-scope">
    <div className="filter-row">
      <label>Find symbols<input placeholder="Filter symbol choices" value={symbolTerm} onChange={(event) => setSymbolTerm(event.target.value)} /></label>
      <label>Entry symbol<select value={target} onChange={(event) => setTarget(event.target.value)}><option value="">All call relationships</option>{[...options].map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Trace to<select value={end} onChange={(event) => { setEnd(event.target.value); setShowPaths(false) }}><option value="">Select a symbol</option>{[...options].map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <button className="btn" disabled={!target || !end} onClick={() => setShowPaths(true)}>Find call paths</button>
    </div>
    {symbols.error && <Notice error>{symbols.error.message}</Notice>}
    {showPaths && target && end && <QueryState query={paths}>{paths.data && <Section title="Static call paths">
      <p className="muted">{paths.data.note}</p>
      {paths.data.paths.length === 0 && <p className="muted">No static paths found.</p>}
      {paths.data.paths.map((path, index) => <details key={index}><summary>Path {index + 1} · {path.length} edges · <Confidence value={path.confidence} /></summary><PathEdges edges={path.edges} open={open} /></details>)}
      {paths.data.unresolved.map((item) => <div key={item.node}><button className="text-link" onClick={() => {
        const node = nodes.find((candidate) => candidate.id === item.node)
        if (node) select({ node })
      }} disabled={!nodes.some((node) => node.id === item.node)}>{item.label}</button> · {item.count} unresolved calls</div>)}
    </Section>}</QueryState>}
  </div>
}

export function GraphPage({ id, kind, consent, select, open, initialFocus }: { id: string; initialFocus?: string; kind: 'dependencies' | 'calls' | 'architecture'; consent: boolean; select: (selection: GraphSelection) => void; open: OpenSource }) {
  const [focus, setFocus] = useState(initialFocus ?? '')
  const [entry, setEntry] = useState('')
  const [depth, setDepth] = useState(2)
  const [direction, setDirection] = useState<'both' | 'in' | 'out'>('both')
  const [nodeType, setNodeType] = useState<Kind | ''>('')
  const [edgeType, setEdgeType] = useState<Relation | ''>('')
  const [confidence, setConfidence] = useState<Strength>('unresolved')
  const [term, setTerm] = useState('')
  const [filters, setFilters] = useState(false)
  const [layers, setLayers] = useState(false)
  const [grouped, setGrouped] = useState(false)
  const [ai, setAi] = useState(false)
  const [groupDepth, setGroupDepth] = useState<number>()
  const view = kind === 'dependencies' ? (grouped ? 'package' : 'file') : kind === 'calls' ? 'symbol' : 'architecture'
  const useEntry = kind === 'calls' && !!entry
  const groupQuery = useQuery({
    queryKey: ['data', id, 'architecture', ai && consent, groupDepth],
    enabled: kind === 'architecture',
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/architecture', { params: { path: repoParams(id), query: { ai: ai && consent, group_depth: groupDepth } }, signal })),
  })
  const graph = useQuery({
    queryKey: ['data', id, 'graph', view, focus, depth, direction, nodeType, edgeType, confidence],
    enabled: !useEntry,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/graph', {
      params: { path: repoParams(id), query: { view, focus: focus || undefined, depth, direction, node_types: nodeType ? [nodeType] : undefined, edge_types: edgeType ? [edgeType] : kind === 'calls' ? ['calls'] : undefined, min_confidence: confidence, max_nodes: CAP } }, signal,
    })),
  })
  const callGraph = useQuery({
    queryKey: ['data', id, 'callgraph', entry, depth, confidence],
    enabled: useEntry,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/callgraph', { params: { path: repoParams(id), query: { entry, depth, min_confidence: confidence, max_nodes: CAP } }, signal })),
  })
  const result = useEntry ? callGraph.data : graph.data
  const visible = useMemo(() => limitGraph(result?.nodes ?? [], result?.edges ?? [], nodeType, edgeType || (kind === 'calls' ? 'calls' : ''), confidence), [result, nodeType, edgeType, confidence, kind])
  function expand(node: string) {
    setFocus(node)
    setEntry('')
  }
  const architecture = groupQuery.data

  return <Pane>
    <PageTitle title={kind === 'dependencies' ? 'Dependency graph' : kind === 'calls' ? 'Call graph' : 'Architecture'}
      detail={kind === 'calls' ? 'Static call graph — not a runtime trace' : kind === 'dependencies' ? 'Explore imports and relationships across the indexed source.' : 'Subsystems and layers inferred from repository structure and imports.'}>
      <button className={'btn' + (filters ? ' active' : '')} aria-expanded={filters} onClick={() => setFilters(!filters)}><SlidersHorizontal size={15} /> Filters</button>
    </PageTitle>
    <div className="graph-toolbar">
      <div className="actions graph-views">
        {kind === 'dependencies' && <><button className={!grouped ? 'active' : ''} onClick={() => { setGrouped(false); setFocus('') }}><Network size={15} /> Files</button><button className={grouped ? 'active' : ''} onClick={() => { setGrouped(true); setFocus('') }}><Layers3 size={15} /> Packages</button></>}
        {kind === 'architecture' && <><button className={!layers ? 'active' : ''} onClick={() => setLayers(false)}><Network size={15} /> Subsystems</button><button className={layers ? 'active' : ''} onClick={() => setLayers(true)}><Layers3 size={15} /> Layers</button></>}
        {focus && <button className="btn" onClick={() => setFocus('')}><Focus size={14} />{focus}<RotateCcw size={13} /></button>}
      </div>
      <label className="field-with-icon"><Search size={15} /><input aria-label="Find graph nodes" placeholder="Find a node…" value={term} onChange={(event) => setTerm(event.target.value)} /></label>
    </div>
    {filters && <div className="filter-row">
      <label>Node type<select value={nodeType} onChange={(event) => setNodeType(event.target.value as Kind | '')}><option value="">All nodes</option>{nodeTypes.map((type) => <option key={type}>{type}</option>)}</select></label>
      {kind !== 'calls' && <label>Edge type<select value={edgeType} onChange={(event) => setEdgeType(event.target.value as Relation | '')}><option value="">All relationships</option>{edgeTypes.map((type) => <option key={type} value={type}>{words(type)}</option>)}</select></label>}
      <label>Confidence<select value={confidence} onChange={(event) => setConfidence(event.target.value as Strength)}><option value="unresolved">All confidence levels</option><option value="inferred">Inferred or confirmed</option><option value="confirmed">Confirmed only</option></select></label>
      <label>Depth<select value={depth} onChange={(event) => setDepth(Number(event.target.value))}>{[1, 2, 3, 4].map((value) => <option key={value}>{value}</option>)}</select></label>
      {!useEntry && <label>Direction<select value={direction} onChange={(event) => setDirection(event.target.value as typeof direction)}><option value="both">Both</option><option value="in">Incoming</option><option value="out">Outgoing</option></select></label>}
      {kind === 'architecture' && <label>Layer grouping<select value={groupDepth ?? ''} onChange={(event) => setGroupDepth(Number(event.target.value) || undefined)}><option value="">Default</option>{[1, 2, 3, 4].map((value) => <option key={value}>{value}</option>)}</select></label>}
    </div>}
    {kind === 'calls' && <CallScope id={id} target={entry} setTarget={(node) => { setEntry(node); setFocus('') }} depth={depth} confidence={confidence} nodes={result?.nodes ?? []} select={select} open={open} />}
    {!layers && <><QueryState query={useEntry ? callGraph : graph}>
      {result && <><GraphCanvas {...visible} term={term} layout={kind === 'dependencies' ? 'fcose' : 'dagre'} select={select} expand={expand} />
      {(result.truncated || result.nodes.length > CAP) && <Notice>Graph capped at {CAP} nodes. Narrow the filters or focus on a node to explore more.</Notice>}
      {useEntry && callGraph.data?.unresolved.length ? <Section title="Unresolved call sites"><ul className="compact">{callGraph.data.unresolved.map((node) => <li key={node.node}><code>{node.label}</code> · {node.count}{node.examples.length > 0 && <span> · {node.examples.join(', ')}</span>}</li>)}</ul></Section> : null}</>}
    </QueryState>{!result && <Legend />}</>}
    {kind === 'architecture' && <QueryState query={groupQuery}>{architecture && <>
      {layers && <div className="flow"><Legend />{[...architecture.layers].sort((a, b) => a.order - b.order).map((layer) => <Section key={layer.name} title={words(layer.name)}>
        <ul className="rows">{architecture.subsystems.filter((system) => system.layer === layer.name && (!term || (system.name + ' ' + system.path).toLowerCase().includes(term.toLowerCase()))).map((system) => <li key={system.id}><div><button className="text-link mono" onClick={() => { expand(system.id); setLayers(false) }}>{system.name}</button><small>{system.path} · {system.files} files · {system.layer_evidence}</small></div></li>)}</ul>
      </Section>)}</div>}
      <div className="two-col">
        <Section title="Layer observations">{architecture.violations.length ? <ul className="rows">{architecture.violations.map((violation, index) => <li key={index}><div><p>{violation.source_layer} → {violation.target_layer} · {violation.edge_count}</p>{violation.examples.map((item, i) => <EvidenceLink key={i} evidence={item} open={open} />)}</div></li>)}</ul> : <p className="muted">No layer violations were reported.</p>}</Section>
        <Section title="External integrations">{architecture.integrations.length ? <ul className="rows">{architecture.integrations.map((group) => <li key={group.category}><strong>{group.category}</strong><code>{group.externals.join(', ')}</code></li>)}</ul> : <p className="muted">No integrations were classified.</p>}</Section>
      </div>
      {architecture.cycles.length > 0 && <Section title="Cycles"><ul className="compact">{architecture.cycles.map((cycle, index) => <li key={index}><code>{cycle.members.join(' → ')}</code></li>)}</ul></Section>}
      <Interpretation data={architecture} requested={ai} request={() => setAi(true)} open={open} consent={consent} architecture />
    </>}</QueryState>}
  </Pane>
}
