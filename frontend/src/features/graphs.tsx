import { useQuery } from '@tanstack/react-query'
import { Focus, Layers3, Network, RotateCcw, Search, SlidersHorizontal } from 'lucide-react'
import { lazy, Suspense, useMemo, useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { operations } from '@/api/schema'
import type { Schema } from '@/api/types'
import { Confidence, Cycles, EvidenceLink, FileLink, Legend, LoadingSkeleton, Notice, PageTitle, Pane, QueryState, Section, SymbolLink } from './ui'
import { repoParams, words } from './common'
import type { InspectSymbol, OpenSource } from './common'
import { capGraph, CAP, edgeTypes, limitGraph, MAX_GRAPH_ELEMENTS, nodeTypes } from './graph-data'
import type { GraphCanvasProps, GraphSelection, Kind, Node, Relation, Strength } from './graph-data'
import { symbolsQuery } from './queries'
import { Interpretation } from './interpretation'
import type { RepoAi } from './consent'

const Canvas = lazy(() => import('./graph-canvas'))

export function GraphCanvas({ nodes, edges, highlighted, ...props }: GraphCanvasProps) {
  const bounded = useMemo(() => capGraph(nodes, edges), [nodes, edges])
  const visible = useMemo(() => bounded.capped && highlighted ? capGraph(nodes, edges, highlighted) : bounded, [bounded, nodes, edges, highlighted])
  return <>
    {visible.capped && <Notice>Showing {visible.nodes.length + visible.edges.length} of {nodes.length + edges.length} graph elements. The display limit is {CAP} nodes and {MAX_GRAPH_ELEMENTS.toLocaleString()} total elements. Focus on a node, narrow the filters, or switch dependencies to Packages.</Notice>}
    <Suspense fallback={<LoadingSkeleton label="Loading graph renderer…" />}><Canvas {...props} nodes={visible.nodes} edges={visible.edges} highlighted={highlighted} /></Suspense>
  </>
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

/** One end of a path edge: a symbol opens its details, a file its source. */
function PathStep({ node, label, open, inspect }: { node: string; label: string; open: OpenSource; inspect: InspectSymbol }) {
  const [kind, id] = node.split(':')
  if (kind === 'symbol') return <SymbolLink symbol={{ id: Number(id), name: label }} inspect={inspect} />
  if (kind === 'file') return <FileLink path={label} open={open} />
  return <code>{label}</code>
}

export function PathEdges({ edges, open, inspect }: { edges: Schema<'PathEdge'>[]; open: OpenSource; inspect: InspectSymbol }) {
  return <ol className="path-edges">{edges.map((edge, index) => <li key={index}>
    <div className="mono path-step"><PathStep node={edge.source} label={edge.source_label} open={open} inspect={inspect} /> <span className="muted">→</span> <PathStep node={edge.target} label={edge.target_label} open={open} inspect={inspect} /></div>
    <div className="actions"><small>{words(edge.type)}</small><Confidence value={edge.confidence} />{edge.path && <FileLink path={edge.path} start={edge.line ?? undefined} open={open} />}</div>
  </li>)}</ol>
}

function CallScope({ id, target, setTarget, depth, confidence, nodes, select, open, inspect }: { id: string; target: string; setTarget: (target: string) => void; depth: number; confidence: Strength; nodes: Node[]; select: (selection: GraphSelection) => void; open: OpenSource; inspect: InspectSymbol }) {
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
      {paths.data.paths.length > 0 && <Legend explain />}
      {paths.data.paths.length === 0 && <p className="muted">No static paths found.</p>}
      {paths.data.paths.map((path, index) => <details key={index}><summary>Path {index + 1} · {path.length} edges · <Confidence value={path.confidence} /></summary><PathEdges edges={path.edges} open={open} inspect={inspect} /></details>)}
      {paths.data.unresolved.map((item) => <div key={item.node}><button className="text-link" onClick={() => {
        const node = nodes.find((candidate) => candidate.id === item.node)
        if (node) select({ node })
      }} disabled={!nodes.some((node) => node.id === item.node)}>{item.label}</button> · {item.count} unresolved calls</div>)}
    </Section>}</QueryState>}
  </div>
}

export function GraphPage({ id, kind, ai, select, open, inspect, initialFocus }: { id: string; initialFocus?: string; kind: 'dependencies' | 'calls' | 'architecture'; ai: RepoAi; select: (selection: GraphSelection) => void; open: OpenSource; inspect: InspectSymbol }) {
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
  const [groupDepth, setGroupDepth] = useState<number>()
  const [showMetrics, setShowMetrics] = useState(false)
  const view = kind === 'dependencies' ? (grouped ? 'package' : 'file') : kind === 'calls' ? 'symbol' : 'architecture'
  const useEntry = kind === 'calls' && !!entry
  const metrics = useQuery({
    queryKey: ['data', id, 'metrics'],
    enabled: showMetrics,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/metrics', { params: { path: repoParams(id) }, signal })),
  })
  const groupQuery = useQuery({
    queryKey: ['data', id, 'architecture', false, groupDepth],
    enabled: kind === 'architecture',
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/architecture', { params: { path: repoParams(id), query: { ai: false, group_depth: groupDepth } }, signal })),
  })
  const graphScope = {
    view, focus: focus || undefined, depth, direction, node_types: nodeType ? [nodeType] : undefined,
    edge_types: edgeType ? [edgeType] : kind === 'calls' ? ['calls'] : undefined, min_confidence: confidence, max_nodes: CAP,
    group_depth: groupDepth,
  } satisfies operations['get_graph']['parameters']['query']
  const graph = useQuery({
    queryKey: ['data', id, 'graph', graphScope],
    enabled: !useEntry && !layers,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/graph', {
      params: { path: repoParams(id), query: graphScope }, signal,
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
  function focusArchitecture(node: string) {
    expand(node)
    setLayers(false)
  }
  const architecture = groupQuery.data

  return <Pane>
    <PageTitle title={kind === 'dependencies' ? 'Dependency graph' : kind === 'calls' ? 'Call graph' : 'Architecture'}
      detail={kind === 'calls' ? 'Static call graph — not a runtime trace' : kind === 'dependencies' ? 'Explore imports and relationships across the indexed source.' : 'Subsystems and layers inferred from repository structure and imports.'}>
      <button className={'btn' + (filters ? ' active' : '')} aria-expanded={filters} onClick={() => setFilters(!filters)}><SlidersHorizontal size={15} /> Filters</button>
    </PageTitle>
    <div className="graph-toolbar">
      <div className="actions graph-views">
        {kind === 'dependencies' && <><button aria-pressed={!grouped} className={!grouped ? 'active' : ''} onClick={() => { setGrouped(false); setFocus(''); setNodeType('') }}><Network size={15} /> Files</button><button aria-pressed={grouped} className={grouped ? 'active' : ''} onClick={() => { setGrouped(true); setFocus(''); setNodeType('') }}><Layers3 size={15} /> Packages</button></>}
        {kind === 'architecture' && <><button aria-pressed={!layers} className={!layers ? 'active' : ''} onClick={() => setLayers(false)}><Network size={15} /> Subsystems</button><button aria-pressed={layers} className={layers ? 'active' : ''} onClick={() => setLayers(true)}><Layers3 size={15} /> Layers</button></>}
        {focus && <button className="btn" aria-label="Clear graph focus" onClick={() => setFocus('')}><Focus size={14} />{visible.nodes.find((node) => node.id === focus)?.label ?? focus}<RotateCcw size={13} /></button>}
      </div>
      <label className="field-with-icon"><Search size={15} /><input aria-label="Find graph nodes" placeholder="Find a node…" value={term} onChange={(event) => setTerm(event.target.value)} /></label>
    </div>
    {filters && <div className="filter-row">
      <label>Node type<select value={nodeType} onChange={(event) => { setNodeType(event.target.value as Kind | ''); setFocus('') }}><option value="">All nodes</option>{nodeTypes.map((type) => <option key={type}>{type}</option>)}</select></label>
      {kind !== 'calls' && <label>Edge type<select value={edgeType} onChange={(event) => setEdgeType(event.target.value as Relation | '')}><option value="">All relationships</option>{edgeTypes.map((type) => <option key={type} value={type}>{words(type)}</option>)}</select></label>}
      <label>Confidence<select value={confidence} onChange={(event) => setConfidence(event.target.value as Strength)}><option value="unresolved">All confidence levels</option><option value="inferred">Inferred or confirmed</option><option value="confirmed">Confirmed only</option></select></label>
      <label>Depth<select value={depth} onChange={(event) => setDepth(Number(event.target.value))}>{[1, 2, 3, 4].map((value) => <option key={value}>{value}</option>)}</select></label>
      {!useEntry && <label>Direction<select value={direction} onChange={(event) => setDirection(event.target.value as typeof direction)}><option value="both">Both</option><option value="in">Incoming</option><option value="out">Outgoing</option></select></label>}
      {kind === 'architecture' && <label>Grouping depth<select value={groupDepth ?? ''} onChange={(event) => {
        setGroupDepth(Number(event.target.value) || undefined)
        setFocus('')
      }}><option value="">Default</option>{[1, 2, 3, 4, 5].map((value) => <option key={value}>{value}</option>)}</select></label>}
    </div>}
    {kind === 'calls' && <CallScope id={id} target={entry} setTarget={(node) => { setEntry(node); setFocus('') }} depth={depth} confidence={confidence} nodes={result?.nodes ?? []} select={select} open={open} inspect={inspect} />}
    {!layers && <><QueryState query={useEntry ? callGraph : graph}>
      {result && <>
      {result.truncated && <Notice>The API returned {result.nodes.length}{'total_nodes' in result && ` of ${result.total_nodes}`} nodes. Narrow the filters or focus on a node to explore more.</Notice>}
      <GraphCanvas {...visible} term={term} layout={kind === 'dependencies' ? 'fcose' : 'dagre'} select={select} expand={expand} />
      {useEntry && callGraph.data?.unresolved.length ? <Section title="Unresolved call sites"><ul className="compact">{callGraph.data.unresolved.map((node) => <li key={node.node}><code>{node.label}</code> · {node.count}{node.examples.length > 0 && <span> · {node.examples.join(', ')}</span>}</li>)}</ul></Section> : null}</>}
    </QueryState>{!result && <Legend />}</>}
    {kind !== 'architecture' && <details onToggle={(event) => { if (event.currentTarget.open) setShowMetrics(true) }}><summary>Repository graph metrics</summary>
      {showMetrics && <QueryState query={metrics}>{metrics.data && <>
        <p className="muted">{metrics.data.node_count} nodes · {metrics.data.edge_count} relationships · condensation depth {metrics.data.condensation_depth}</p>
        <p className="muted">{metrics.data.betweenness_sampled ? 'Betweenness is sampled.' : 'Betweenness is computed across the full graph.'}</p>
        <div className="two-col">{(kind === 'dependencies'
          ? ([['Top files by PageRank', metrics.data.file_pagerank], ['Top files by betweenness', metrics.data.file_betweenness]] as const)
          : ([['Top symbols by PageRank', metrics.data.symbol_pagerank], ['Top symbols by betweenness', metrics.data.symbol_betweenness]] as const)
        ).map(([label, ranked]) => <Section key={label} title={label}>{ranked.length ? <ul className="rows">{ranked.map((node) => <li key={node.id}><button className="text-link mono" onClick={() => { if (grouped) setGrouped(false); setNodeType(''); expand(node.id) }}>{node.label}</button><small className="mono">{node.value.toPrecision(3)}</small></li>)}</ul> : <p className="muted">No nodes to rank.</p>}</Section>)}</div>
      </>}</QueryState>}
    </details>}
    {kind === 'architecture' && <QueryState query={groupQuery}>{architecture && <>
      {layers && <div className="flow">{[...architecture.layers].sort((a, b) => a.order - b.order).map((layer) => <Section key={layer.name} title={words(layer.name)} action={layer.subsystems.length > 0 && <button className="btn" aria-label={`Focus ${words(layer.name)} layer`} onClick={() => focusArchitecture(`layer:${layer.name}`)}>Focus layer</button>}>
        <ul className="rows">{architecture.subsystems.filter((system) => system.layer === layer.name && (!term || (system.name + ' ' + system.path).toLowerCase().includes(term.toLowerCase()))).map((system) => <li key={system.id}><div><button className="text-link mono" onClick={() => focusArchitecture(system.id)}>{system.name}</button><small>{system.path} · {system.files} files · {system.layer_evidence}</small></div></li>)}</ul>
      </Section>)}</div>}
      <div className="two-col">
        <Section title="Layer observations">{architecture.violations.length ? <ul className="rows">{architecture.violations.map((violation, index) => <li key={index}><div><p>{violation.source_layer} → {violation.target_layer} · {violation.edge_count}</p>{violation.examples.map((item, i) => <EvidenceLink key={i} evidence={item} open={open} />)}</div></li>)}</ul> : <p className="muted">No layer violations were reported.</p>}</Section>
        <Section title="External integrations">{architecture.integrations.length ? <ul className="rows">{architecture.integrations.map((group) => <li key={group.category}><strong>{group.category}</strong><code>{group.externals.join(', ')}</code></li>)}</ul> : <p className="muted">No integrations were classified.</p>}</Section>
      </div>
      {architecture.cycles.length > 0 && <Section title="Cycles"><Cycles items={architecture.cycles} open={open} /></Section>}
      <Interpretation key={JSON.stringify([ai.provider, ai.model, ai.granted, groupDepth])} id={id} kind="architecture" groupDepth={groupDepth} open={open} ai={ai} />
    </>}</QueryState>}
  </Pane>
}
