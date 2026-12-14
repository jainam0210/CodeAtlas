import { useMutation, useQuery } from '@tanstack/react-query'
import { Download, FileJson, GitBranch, GitCommitHorizontal, Radar } from 'lucide-react'
import { useMemo, useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { ExportEnvelope, RepoDetail, Schema } from '@/api/types'
import { GraphCanvas, PathEdges } from './graphs'
import { edgeTypes, impactGraph } from './graph-data'
import type { GraphSelection } from './graph-data'
import { symbolsQuery, treeQuery } from './queries'
import { flattenTree } from './navigation'
import { Confidence, FileLink, Notice, PageTitle, Pane, Pending, QueryState, Section } from './ui'
import { download, formatNumber, repoParams, words } from './common'
import type { OpenSource } from './common'

export function Impact({ id, initialTarget, open, select }: { id: string; initialTarget?: string; open: OpenSource; select: (selection: GraphSelection) => void }) {
  const [query, setQuery] = useState('')
  const [target, setTarget] = useState(initialTarget ?? '')
  const [choice, setChoice] = useState(initialTarget ?? '')
  const [depth, setDepth] = useState(5)
  const [confidence, setConfidence] = useState<Schema<'Confidence'>>('inferred')
  const [edgeType, setEdgeType] = useState<Schema<'EdgeType'> | ''>('')
  const [selected, setSelected] = useState('')
  const tree = useQuery(treeQuery(id))
  const symbols = useQuery(symbolsQuery(id, query))
  const filePath = choice.startsWith('path:') ? choice.slice(5) : null
  const fileGraph = useQuery({
    queryKey: ['data', id, 'target-file'],
    enabled: filePath != null,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/graph', { params: {
      path: repoParams(id), query: { view: 'file', min_confidence: 'unresolved', max_nodes: 2000 },
    }, signal })),
  })
  const requestedTarget = filePath ? fileGraph.data?.nodes.find((node) => node.kind === 'file' && node.path === filePath)?.id : choice
  const files = flattenTree(tree.data?.children ?? []).filter((file) => file.kind === 'file' && file.path.toLowerCase().includes(query.toLowerCase()))
  const foundChoice = filePath ? files.some((file) => file.path === filePath) : symbols.data?.items.some((symbol) => choice === 'symbol:' + symbol.id)
  const impact = useQuery({
    queryKey: ['data', id, 'impact', target, depth, confidence, edgeType],
    enabled: !!target,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/impact', { params: {
      path: repoParams(id), query: { target, depth, min_confidence: confidence, max_nodes: 300, edge_types: edgeType ? [edgeType] : undefined },
    }, signal })),
  })
  const data = impact.data
  const graph = useMemo(() => impactGraph(data), [data])
  const displayGraph = useMemo(() => {
    const highlight = graph.paths.get(selected)
    const nodes = [...graph.nodes].sort((left, right) => Number(highlight?.has(right.id) ?? false) - Number(highlight?.has(left.id) ?? false)).slice(0, 300)
    const ids = new Set(nodes.map((node) => node.id))
    return { nodes, edges: graph.edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target)) }
  }, [graph, selected])
  return <Pane>
    <PageTitle title="Potential impact" detail="Trace ranked dependants from indexed static relationships." />
    <form className="filter-row" onSubmit={(event) => { event.preventDefault(); if (requestedTarget) { setTarget(requestedTarget); setSelected('') } }}>
      <label>Find target<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="File path or symbol" /></label>
      <label>Target<select aria-label="Target" required value={choice} onChange={(event) => setChoice(event.target.value)}><option value="">Select a file or symbol</option>
        {choice && !foundChoice && <option value={choice}>{data?.target.id === choice ? data.target.label : filePath ?? choice}</option>}
        <optgroup label="Files">{files.map((file) => <option key={file.path} value={'path:' + file.path}>{file.path}</option>)}</optgroup>
        <optgroup label="Symbols">{symbols.data?.items.map((symbol) => <option key={symbol.id} value={'symbol:' + symbol.id}>{symbol.qualified_name}</option>)}</optgroup>
      </select></label>
      <label>Depth<select value={depth} onChange={(event) => setDepth(Number(event.target.value))}>{[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((value) => <option key={value}>{value}</option>)}</select></label>
      <label>Confidence<select value={confidence} onChange={(event) => setConfidence(event.target.value as Schema<'Confidence'>)}><option value="confirmed">Confirmed only</option><option value="inferred">Inferred or confirmed</option><option value="unresolved">All confidence levels</option></select></label>
      <label>Relationship<select value={edgeType} onChange={(event) => setEdgeType(event.target.value as typeof edgeType)}><option value="">Default relationships</option>{edgeTypes.map((value) => <option key={value} value={value}>{words(value)}</option>)}</select></label>
      <button className="btn primary" disabled={!requestedTarget}><Radar size={16} /> Analyze</button>
    </form>
    {tree.error && <Notice error>{tree.error.message}</Notice>}{symbols.error && <Notice error>{symbols.error.message}</Notice>}
    {filePath && fileGraph.isPending && <Pending label="Finding the file in the index…" />}
    {filePath && fileGraph.error && <Notice error>{fileGraph.error.message}</Notice>}
    {filePath && fileGraph.data && !requestedTarget && <Notice>This file has no node in the available file graph. Select another file or an indexed symbol.</Notice>}
    {target ? <QueryState query={impact}>{data && <>
      <Notice>{data.limits_note}</Notice>
      {data.cycle_warning && <Notice>{data.cycle_warning}</Notice>}
      {(data.truncated || graph.nodes.length > 300) && <Notice>Analysis graph is limited to 300 nodes.</Notice>}
      <Section title={data.target.label} action={data.target.path && <FileLink path={data.target.path} open={open}>Open source</FileLink>}>
        <GraphCanvas {...displayGraph} layout="dagre" highlighted={graph.paths.get(selected)} select={select} />
      </Section>
      {([['Direct dependants', data.direct], ['Transitive dependants', data.transitive]] as const).map(([label, items]) => <Section key={label} title={label} action={<span className="pill">{items.length}</span>}>
        {items.length === 0 && <p className="muted">No dependants were found at this scope.</p>}
        <div className="flow">{[...items].sort((left, right) => right.score - left.score).map((item) => <details key={item.id} onToggle={(event) => { if (event.currentTarget.open) setSelected(item.id) }}>
          <summary><span className="mono">{item.label}</span> · <Confidence value={item.path_confidence} /> · <small>score {Number(item.score.toPrecision(4))}</small></summary>
          <div className="flow"><p>{item.reason}</p><div className="actions">{item.path && <FileLink path={item.path} open={open} />}<button className="btn" onClick={() => setSelected(item.id)}>Highlight path</button></div><PathEdges edges={item.path_edges} open={open} /></div>
        </details>)}</div>
      </Section>)}
      <div className="two-col"><Section title="Affected endpoints"><ul className="rows">{data.affected_endpoints.map((endpoint) => <li key={endpoint.endpoint_id}><FileLink path={endpoint.file} start={endpoint.line} open={open}>{endpoint.method} {endpoint.path}</FileLink></li>)}</ul>{!data.affected_endpoints.length && <p className="muted">None found.</p>}</Section>
        <Section title="Related tests"><ul className="rows">{data.related_tests.map((test) => <li key={test.path}><FileLink path={test.path} open={open} /><Confidence value={test.confidence} /></li>)}</ul>{!data.related_tests.length && <p className="muted">None found.</p>}</Section></div>
      <div className="two-col"><Section title="Related modules"><ul className="rows">{data.related_modules.map((group) => <li key={group.name}><span>{group.name}</span><small>{group.node_ids.length} dependants</small></li>)}</ul></Section>
        <Section title="Co-change signal"><ul className="rows">{data.cochange.map((signal) => <li key={signal.path}><FileLink path={signal.path} open={open} /><small>{signal.support} commits · {(signal.confidence * 100).toFixed(0)}%</small></li>)}</ul></Section></div>
    </>}</QueryState> : <div className="empty"><Radar size={25} /><p>Choose a target to trace potential changes.</p></div>}
  </Pane>
}

function ActivityChart({ weeks }: { weeks: Schema<'ActivityWeek'>[] }) {
  const max = Math.max(1, ...weeks.map((week) => Math.max(week.commits, week.files_changed)))
  return weeks.length > 0 ? <div className="flow">
    <section className="chart" aria-label="Weekly commits and files changed">{weeks.map((week) => <div key={week.week_start} className="chart-week" title={`${week.week_start}: ${week.commits} commits, ${week.files_changed} files changed`}><div className="chart-bar commits" style={{ height: `${(week.commits / max) * 100}%` }} /><div className="chart-bar changes" style={{ height: `${(week.files_changed / max) * 100}%` }} /></div>)}</section>
    <div className="chart-legend"><span><i className="chart-bar commits" /> Commits</span><span><i className="chart-bar changes" /> Files changed</span><small className="mono">{weeks[0]?.week_start} → {weeks.at(-1)?.week_start}</small></div>
    <details><summary>Weekly values</summary><div className="table-scroll"><table><thead><tr><th>Week</th><th>Commits</th><th>Files changed</th></tr></thead><tbody>{weeks.map((week) => <tr key={week.week_start}><th>{week.week_start}</th><td>{week.commits}</td><td>{week.files_changed}</td></tr>)}</tbody></table></div></details>
  </div> : <p className="muted">No Git activity in this window.</p>
}

export function GitInsights({ repo, open }: { repo: RepoDetail; open: OpenSource }) {
  const id = repo.id
  const [path, setPath] = useState('')
  const [page, setPage] = useState(1)
  const [weeks, setWeeks] = useState(20)
  const enabled = repo.capabilities.git
  const hot = useQuery({ queryKey: ['data', id, 'hotspots'], enabled, queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/git/hotspots', { params: { path: repoParams(id) }, signal })) })
  const activity = useQuery({ queryKey: ['data', id, 'activity', weeks], enabled, queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/git/activity', { params: { path: repoParams(id), query: { weeks } }, signal })) })
  const history = useQuery({ queryKey: ['data', id, 'history', path, page], enabled, queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/git/history', { params: { path: repoParams(id), query: { path: path || undefined, page, page_size: 15 } }, signal })) })
  const cochange = useQuery({ queryKey: ['data', id, 'cochange', path], enabled, queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/git/cochange', { params: { path: repoParams(id), query: { path: path || undefined } }, signal })) })
  const choose = (file: string) => { setPath(file); setPage(1) }
  return <Pane><PageTitle title="Git insights" detail="Explore change activity, hotspots, and files that change together." />
    {!enabled ? <Notice>{repo.capabilities.git_reason ?? 'Git history is unavailable for this repository.'}</Notice> : <>
      <Section title="Weekly churn" action={<label className="inline-field">Window <select value={weeks} onChange={(event) => setWeeks(Number(event.target.value))}><option value={12}>12 weeks</option><option value={20}>20 weeks</option><option value={52}>52 weeks</option></select></label>}>
        <QueryState query={activity}>{activity.data && <ActivityChart weeks={activity.data.weeks} />}</QueryState>
      </Section>
      <Section title="Hotspots"><QueryState query={hot}>{hot.data && <>
        <p className="muted">{formatNumber(hot.data.commits_analyzed)} commits analyzed over {hot.data.window_months} months{hot.data.history_truncated && ' · history window capped'}</p>
        <div className="table-scroll"><table><thead><tr><th>File</th><th>Commits</th><th>Lines</th><th>Hotspot score</th><th>History</th></tr></thead><tbody>{hot.data.items.map((item) => <tr key={item.path}><th><FileLink path={item.path} open={open} /></th><td>{item.commits_12m}</td><td>{item.loc}</td><td>{item.score.toPrecision(3)}</td><td><button className="text-link" onClick={() => choose(item.path)}>Inspect changes</button></td></tr>)}</tbody></table></div>
        {hot.data.items.length === 0 && <p className="muted">No hotspots in the analyzed history.</p>}
      </>}</QueryState></Section>
      <Section title="Co-change" action={path && <button className="btn" onClick={() => choose('')}>All files</button>}><QueryState query={cochange}>{cochange.data && <>
        {path && <p className="mono muted">{path}</p>}
        <ul className="rows">{cochange.data.items.map((pair, index) => <li key={index}><div><FileLink path={pair.path} open={open} /><FileLink path={pair.other} open={open} /></div><small>{pair.support} shared commits · {(pair.confidence * 100).toFixed(0)}% forward · {(pair.reverse_confidence * 100).toFixed(0)}% reverse</small></li>)}</ul>
        {!cochange.data.items.length && <p className="muted">No pairs met the minimum support of {cochange.data.min_support} commits.</p>}
      </>}</QueryState></Section>
      <Section title={path ? 'File history' : 'Repository history'} action={<GitCommitHorizontal size={17} />}><QueryState query={history}>{history.data && <>
        {path && <FileLink path={path} open={open} />}
        {history.data.stats && <p className="muted">+{history.data.stats.lines_added} / −{history.data.stats.lines_deleted} lines across {history.data.stats.commits} commits</p>}
        <ul className="rows">{history.data.items.map((item) => <li key={item.sha}><div><p>{item.subject}</p><small className="mono">{item.sha.slice(0, 8)} · {item.committed_at.slice(0, 10)}</small></div><small>{item.added != null && item.deleted != null ? `+${item.added} / −${item.deleted}` : `${item.files_changed} files`}</small></li>)}</ul>
        {history.data.items.length === 0 && <p className="muted">No commits in this view.</p>}
        <div className="actions"><button className="btn" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><button className="btn" disabled={page * history.data.page_size >= history.data.total} onClick={() => setPage(page + 1)}>Next</button></div>
      </>}</QueryState></Section>
    </>}
  </Pane>
}

const exportKinds = [
  ['overview', 'Overview', 'Repository facts and evidence'], ['architecture', 'Architecture', 'Subsystems, layers, and observations'],
  ['dependencies', 'Dependencies', 'Relationship graph and confidence'], ['learning', 'Learning guide', 'Reading order, exercises, and quizzes'],
  ['interview', 'Interview bank', 'Questions and evidence-backed answers'], ['saved_answers', 'Saved answers', 'Saved responses and their citations'],
  ['normalized', 'Normalized index', 'Symbols and edges for evaluation'],
] as const

export function ExportPage({ repo }: { repo: RepoDetail }) {
  const [kind, setKind] = useState<ExportEnvelope['kind']>('overview')
  const [format, setFormat] = useState<'md' | 'json'>('md')
  const save = useMutation({
    mutationFn: async () => {
      const selectedFormat = kind === 'normalized' ? 'json' : format
      const result = await api.GET('/api/repos/{repo_id}/export', { params: { path: repoParams(repo.id), query: { kind, format: selectedFormat } },
        headers: { Accept: selectedFormat === 'json' ? 'application/json' : 'text/markdown' }, parseAs: 'blob' })
      const blob = unwrap(result)
      download(blob, `${repo.name}-${kind}.${selectedFormat}`)
    },
  })
  return <Pane><PageTitle title="Export" detail="Download indexed facts and cited material for this repository." />
    <Section title="Export content"><div className="export-grid">{exportKinds.map(([value, label, detail]) => <button className={'export-option' + (kind === value ? ' active' : '')} key={value} aria-pressed={kind === value} onClick={() => { setKind(value); save.reset() }}><FileJson size={17} /><span><strong>{label}</strong><small>{detail}</small></span></button>)}</div></Section>
    <Section title="File format"><div className="actions"><label className="inline-field">Format <select value={kind === 'normalized' ? 'json' : format} onChange={(event) => { setFormat(event.target.value as 'md' | 'json'); save.reset() }}>{kind !== 'normalized' && <option value="md">Markdown</option>}<option value="json">JSON</option></select></label><button className="btn primary" disabled={save.isPending} onClick={() => save.mutate()}><Download size={16} /> {save.isPending ? 'Preparing…' : 'Download export'}</button></div>
      {save.error && <Notice error>{save.error.message}</Notice>}{save.isSuccess && <output className="accent">Download started.</output>}
    </Section>
    {repo.head_commit && <div className="page-footer"><GitBranch size={15} /> Indexed commit <code>{repo.head_commit}</code></div>}
  </Pane>
}
