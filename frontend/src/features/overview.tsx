import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Braces, FileCode2, GitBranch, Layers3, Network, RefreshCw, Zap } from 'lucide-react'
import { useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { RepoDetail, Schema } from '@/api/types'
import { useRepoAi } from './consent'
import { Interpretation } from './interpretation'
import { flattenTree, href } from './navigation'
import { languageQuery, treeQuery, useRefresh } from './queries'
import { JobProgress, Status } from './repositories'
import { SemanticIndexingNotice } from './semantic-notice'
import type { SemanticIndexing } from './semantic-state'
import { Cycles, EvidenceLink, FileLink, LanguageBar, LanguageMatrix, Notice, PageTitle, Pane, QueryState, Section } from './ui'
import { formatNumber, repoParams } from './common'
import type { OpenSource } from './common'

function Endpoints({ items, open }: { items: Schema<'EndpointInfo'>[]; open: OpenSource }) {
  const [expanded, setExpanded] = useState<boolean>()
  const [filter, setFilter] = useState('')
  const visible = expanded ?? items.length <= 10
  const term = filter.trim().toLowerCase()
  const matches = items.filter((item) => `${item.method} ${item.path} ${item.evidence.path}`.toLowerCase().includes(term))
  return <Section title={`Endpoints (${items.length})`} action={items.length > 0 && <button className="btn" aria-expanded={visible} aria-controls="overview-endpoints" onClick={() => setExpanded(!visible)}>{visible ? 'Hide endpoints' : 'Show endpoints'}</button>}>
    {items.length === 0 ? <p className="muted">No endpoints were detected.</p> : <div id="overview-endpoints" hidden={!visible}><div className="flow">
      <input aria-label="Filter endpoints" placeholder="Filter by method or path…" value={filter} onChange={(event) => setFilter(event.target.value)} />
      {term && <output className="muted">{matches.length} of {items.length} endpoints</output>}
      {matches.length ? <ul className="rows">{matches.map((endpoint) => <li key={endpoint.id}><div><strong className="mono">{endpoint.method} {endpoint.path}</strong><EvidenceLink evidence={endpoint.evidence} open={open} /></div></li>)}</ul> : <p className="muted">No endpoints match this filter.</p>}
    </div></div>}
  </Section>
}

function Structure({ items, open }: { items: Schema<'StructureEntry'>[]; open: OpenSource }) {
  return <ul className="compact structure">{items.map((item) => <li key={item.path}>{item.kind === 'file' ? <FileLink path={item.path} open={open} /> : <><code>{item.path}/</code><small> · {item.files} files</small>{item.children.length > 0 && <Structure items={item.children} open={open} />}</>}</li>)}</ul>
}

/** A directory has no source page of its own, so it opens to its indexed files. */
function TestDirectory({ id, path, open }: { id: string; path: string; open: OpenSource }) {
  const [shown, setShown] = useState(false)
  const tree = useQuery({ ...treeQuery(id), enabled: shown })
  const files = flattenTree(tree.data?.children ?? []).filter((node) => node.kind === 'file' && node.path.startsWith(path + '/'))
  return <details onToggle={(event) => { if (event.currentTarget.open) setShown(true) }}><summary className="mono">{path}/</summary>
    {shown && <QueryState query={tree}>{files.length > 0 ? <ul className="compact">{files.map((file) => <li key={file.path}><FileLink path={file.path} open={open} /></li>)}</ul> : <p className="muted">No files are indexed in this directory.</p>}</QueryState>}
  </details>
}

export function Overview({ repo, semantic, open }: { repo: RepoDetail; semantic?: SemanticIndexing; open: OpenSource }) {
  const { id } = repo
  const ai = useRepoAi(repo)
  const refresh = useRefresh(id)
  const indexed = repo.status === 'ready' || repo.stats != null
  const overview = useQuery({
    queryKey: ['data', id, 'overview', false],
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/overview', { params: { path: repoParams(id), query: { ai: false } }, signal })),
    enabled: indexed,
  })
  const languages = useQuery(languageQuery)
  const stats = repo.stats
  const job = repo.active_job_id ?? refresh.data?.job.id ?? (repo.status === 'error' ? repo.last_run?.id : undefined)
  const facts = overview.data?.extracted
  const indexedLanguages = facts?.languages ?? stats?.languages ?? []
  return <Pane>
    <PageTitle title={repo.name} detail={<span className="overview-meta"><Status status={repo.status} /><span className="mono">{repo.source}</span></span>}>
      <button className="btn" disabled={refresh.isPending || repo.active_job_id != null} onClick={() => refresh.mutate()}><RefreshCw size={15} /> Refresh index</button>
    </PageTitle>
    {refresh.error && <Notice error>{refresh.error.message}</Notice>}
    {job != null && <JobProgress key={job} repo={id} id={job} />}
    {semantic && <SemanticIndexingNotice state={semantic}>Every other feature is ready to use.</SemanticIndexingNotice>}
    {repo.last_run?.peak_process_tree_rss_mb != null && <p className="muted">Last index run process-tree peak memory · {repo.last_run.peak_process_tree_rss_mb} MiB</p>}
    {repo.error && <Notice error>{repo.error}</Notice>}
    {indexed && <Interpretation key={JSON.stringify([ai.provider, ai.model, ai.granted])} id={id} kind="overview" open={open} ai={ai} />}
    {stats && <div className="metrics-strip">
      {([{ label: 'Files indexed', value: stats.files, icon: FileCode2 }, { label: 'Lines of code', value: stats.loc, icon: Braces }, { label: 'Symbols', value: stats.symbols, icon: Layers3 }, { label: 'Relationships', value: stats.edges, icon: Network }] as const).map((metric) => <div className="metric" key={metric.label}><span><metric.icon size={15} /> {metric.label}</span><strong>{formatNumber(metric.value)}</strong></div>)}
    </div>}
    {!stats && repo.status !== 'ready' && <Notice>{repo.status === 'error' ? 'Refresh the index after fixing the reported error.' : 'Source and analysis will be available when indexing finishes.'}</Notice>}
    {indexed && <>
      <div className="actions"><a className="btn primary" href={href({ repo: id, page: 'source' })}><Braces size={15} /> Browse source <ArrowRight size={15} /></a><a className="btn" href={href({ repo: id, page: 'dependencies' })}><Network size={15} /> Dependency graph</a></div>
      <div className="two-col">
        <Section title="Indexed languages">{indexedLanguages.length > 0 ? <><LanguageBar languages={indexedLanguages} /><ul className="rows">{indexedLanguages.map((entry) => <li key={entry.language}><span>{entry.language} <small className="pill">{entry.tier}</small></span><span className="mono muted">{formatNumber(entry.files)} files · {formatNumber(entry.loc)} lines · {formatNumber(entry.bytes)} bytes</span></li>)}</ul></> : <p className="muted">No languages were indexed.</p>}</Section>
        <Section title="Language support"><QueryState query={languages}><LanguageMatrix languages={(languages.data?.languages ?? []).filter((language) => indexedLanguages.some((item) => item.language.toLowerCase() === language.language.toLowerCase() || language.extensions.includes('.' + item.language.toLowerCase())))} /></QueryState></Section>
      </div>
    </>}
    {indexed && <QueryState query={overview}>{facts && overview.data && <>
      <div><h2>Extracted from the repository</h2>{facts.description && <p className="preserve">{facts.description}</p>}{facts.description_evidence && <EvidenceLink evidence={facts.description_evidence} open={open} />}</div>
      <div className="two-col">
        <Section title="Suggested starting points" action={<Zap size={16} className="accent" />}>
          {facts.starting_points.length > 0 ? <ul className="rows">{facts.starting_points.map((point) => <li key={point.path}><div><FileLink path={point.path} open={open} /><small>{point.reason}</small></div></li>)}</ul> : <p className="muted">No starting points were identified.</p>}
        </Section>
      </div>
      <div className="two-col">
        <Section title="Frameworks and libraries">{facts.frameworks.length > 0 ? <ul className="rows">{facts.frameworks.map((framework) => <li key={framework.name}><div><strong>{framework.name}</strong><small>{framework.category} {framework.version_spec}</small></div><div>{framework.evidence.map((evidence, index) => <EvidenceLink key={index} evidence={evidence} open={open} />)}</div></li>)}</ul> : <p className="muted">No frameworks were detected in indexed manifests.</p>}</Section>
        <Section title="Major modules"><ul className="rows">{facts.major_modules.map((module) => <li key={module.id}><div><a className="text-link mono" href={href({ repo: id, page: 'architecture', target: module.id })}>{module.name}</a><small>{module.files} files · {module.layer}</small></div></li>)}</ul>{facts.major_modules.length === 0 && <p className="muted">No modules were grouped.</p>}</Section>
      </div>
      <div className="two-col">
        {facts.changed_evidence_files?.length ? <Notice>Refresh to update overview evidence for {facts.changed_evidence_files.join(', ')}.</Notice> : null}
        <Section title="Entry points and declarations"><ul className="rows">{facts.entry_points.map((entry, index) => <li key={index}><div><strong>{entry.label}</strong>{entry.target && <EvidenceLink evidence={entry.target} open={open} />}{entry.command && <small className="mono">{entry.command}</small>}<EvidenceLink evidence={entry.evidence} open={open} /></div></li>)}</ul>{facts.entry_points.length === 0 && <p className="muted">No entry points were detected.</p>}</Section>
        <Endpoints items={facts.endpoints} open={open} />
      </div>
      <div className="two-col">
        <Section title="Important files"><ul className="rows">{facts.important_files.map((file) => <li key={file.path}><div><FileLink path={file.path} open={open} /><small>{file.reasons.join(' · ')}</small></div></li>)}</ul></Section>
        <Section title="Repository structure"><Structure items={facts.structure} open={open} /></Section>
      </div>
      <div className="two-col">
        <Section title="Configuration and tests"><h3>Configuration files</h3>{facts.config_files.length === 0 && <p className="muted">None found.</p>}<ul className="compact">{facts.config_files.map((path) => <li key={path}><FileLink path={path} open={open} /></li>)}</ul><h3>Test directories</h3>{facts.test_directories.length > 0 ? facts.test_directories.map((path) => <TestDirectory key={path} id={id} path={path} open={open} />) : <p className="muted">None found.</p>}</Section>
        <Section title="External dependencies"><ul className="rows">{facts.external_dependencies.map((item, index) => <li key={index}><div><code>{item.name}</code><small>{item.ecosystem} · {item.importers} importers {item.version_spec}{item.declaration_scopes?.length ? ` · ${item.declaration_scopes.join(', ')}` : ''}</small>{item.evidence.map((evidence, evidenceIndex) => <EvidenceLink key={evidenceIndex} evidence={evidence} open={open} />)}</div></li>)}</ul></Section>
      </div>
      <Section title="Build and run instructions">{facts.build_instructions.length > 0 ? facts.build_instructions.map((item, index) => <details key={index}><summary>{item.title}</summary><pre>{item.text}</pre>{item.evidence && <EvidenceLink evidence={item.evidence} open={open} />}</details>) : <p className="muted">No instructions were extracted.</p>}</Section>
      <Section title="Dependency cycles">{facts.cycles.length > 0 ? <Cycles items={facts.cycles} open={open} /> : <p className="muted">No cycles were reported.</p>}</Section>
    </>}</QueryState>}
    <footer className="page-footer"><GitBranch size={15} />{repo.branch ?? repo.default_branch ?? 'Local directory'}{repo.head_commit && <code>{repo.head_commit.slice(0, 10)}</code>}</footer>
  </Pane>
}
