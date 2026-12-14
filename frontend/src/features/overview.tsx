import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Braces, FileCode2, GitBranch, Layers3, Network, RefreshCw, Sparkles, Zap } from 'lucide-react'
import { useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { RepoDetail, Schema } from '@/api/types'
import { href } from './navigation'
import { languageQuery, useRefresh } from "./queries"
import { JobProgress, Status } from './repositories'
import { Answer, Citations, EvidenceLink, FileLink, LanguageBar, LanguageMatrix, Markdown, Notice, PageTitle, Pane, QueryState, Section } from './ui'
import { formatNumber, repoParams, words } from './common'
import type { OpenSource } from './common'

export function Interpretation({ data, requested, request, open, consent, architecture }: { data: { ai_status: Schema<'AiStatus'>; ai_error: string | null; ai: Schema<'AIInterpretation'> | null }; requested: boolean; request: () => void; open: OpenSource; consent: boolean; architecture?: boolean }) {
  const interpretation = data.ai
  const items = interpretation ? [interpretation.purpose, interpretation.architectural_style, ...interpretation.patterns].filter((item) => item != null) : []
  return <Section title="AI interpretation" action={<button className="btn" disabled={!consent || requested} onClick={request}><Sparkles size={15} />{requested ? 'Requested' : 'Generate'}</button>}>
    {architecture && <p className="muted">Inferred interpretation</p>}
    {!consent && <p className="muted">Enable AI consent in repository Settings to generate an interpretation.</p>}
    {requested && data.ai_status !== 'ready' && <Notice>{data.ai_error ?? words(data.ai_status)}</Notice>}
    {items.map((item, index) => <div className="flow interpretation" key={index}><div className="actions"><strong>{item.title}</strong><span className="pill">{item.confidence}</span></div><Markdown>{item.text}</Markdown><Citations items={item.citations} open={open} /></div>)}
    {!!interpretation?.not_enough_evidence.length && <Notice><strong>Insufficient evidence</strong><ul className="compact">{interpretation.not_enough_evidence.map((item) => <li key={item}>{item}</li>)}</ul></Notice>}
    {interpretation?.answer && <Answer answer={interpretation.answer} open={open} />}
  </Section>
}

function Structure({ items, open }: { items: Schema<'StructureEntry'>[]; open: OpenSource }) {
  return <ul className="compact structure">{items.map((item) => <li key={item.path}>{item.kind === 'file' ? <FileLink path={item.path} open={open} /> : <><code>{item.path}/</code><small> · {item.files} files</small>{item.children.length > 0 && <Structure items={item.children} open={open} />}</>}</li>)}</ul>
}

export function Overview({ repo, open }: { repo: RepoDetail; open: OpenSource }) {
  const { id } = repo
  const [ai, setAi] = useState(false)
  const refresh = useRefresh(id)
  const indexed = repo.status === 'ready' || repo.stats != null
  const overviewQuery = (requestAi: boolean) => ({
    queryKey: ['data', id, 'overview', requestAi],
    queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/repos/{repo_id}/overview', { params: { path: repoParams(id), query: { ai: requestAi } }, signal })),
  })
  const overview = useQuery({ ...overviewQuery(false), enabled: indexed })
  const interpretation = useQuery({ ...overviewQuery(true), enabled: !!overview.data && ai && repo.ai_consent })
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
    {repo.error && <Notice error>{repo.error}</Notice>}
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
      <div><h2>Extracted from the repository</h2>{facts.description && <Markdown>{facts.description}</Markdown>}{facts.description_evidence && <EvidenceLink evidence={facts.description_evidence} open={open} />}</div>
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
        <Section title="Entry points"><ul className="rows">{facts.entry_points.map((entry, index) => <li key={index}><div><strong>{entry.label}</strong>{entry.command && <small className="mono">{entry.command}</small>}<EvidenceLink evidence={entry.evidence} open={open} /></div></li>)}</ul>{facts.entry_points.length === 0 && <p className="muted">No entry points were detected.</p>}</Section>
        <Section title="Endpoints"><ul className="rows">{facts.endpoints.map((endpoint) => <li key={endpoint.id}><div><strong className="mono">{endpoint.method} {endpoint.path}</strong><EvidenceLink evidence={endpoint.evidence} open={open} /></div></li>)}</ul>{facts.endpoints.length === 0 && <p className="muted">No endpoints were detected.</p>}</Section>
      </div>
      <div className="two-col">
        <Section title="Important files"><ul className="rows">{facts.important_files.map((file) => <li key={file.path}><div><FileLink path={file.path} open={open} /><small>{file.reasons.join(' · ')}</small></div></li>)}</ul></Section>
        <Section title="Repository structure"><Structure items={facts.structure} open={open} /></Section>
      </div>
      <div className="two-col">
        <Section title="Configuration and tests"><ul className="compact">{facts.config_files.map((path) => <li key={path}><FileLink path={path} open={open} /></li>)}</ul>{facts.test_directories.length > 0 && <p className="mono muted">{facts.test_directories.join(', ')}</p>}</Section>
        <Section title="External dependencies"><ul className="rows">{facts.external_dependencies.map((item, index) => <li key={index}><div><code>{item.name}</code><small>{item.ecosystem} · {item.importers} importers {item.version_spec}</small>{item.evidence.map((evidence, evidenceIndex) => <EvidenceLink key={evidenceIndex} evidence={evidence} open={open} />)}</div></li>)}</ul></Section>
      </div>
      <Section title="Build and run instructions">{facts.build_instructions.length > 0 ? facts.build_instructions.map((item, index) => <details key={index}><summary>{item.title}</summary><pre>{item.text}</pre>{item.evidence && <EvidenceLink evidence={item.evidence} open={open} />}</details>) : <p className="muted">No instructions were extracted.</p>}</Section>
      <Section title="Dependency cycles">{facts.cycles.length > 0 ? <ul className="compact">{facts.cycles.map((cycle, index) => <li key={index}><code>{cycle.members.join(' → ')}</code></li>)}</ul> : <p className="muted">No cycles were reported.</p>}</Section>
      {ai && repo.ai_consent ? <QueryState query={interpretation}>{interpretation.data && <Interpretation data={interpretation.data} requested request={() => setAi(true)} open={open} consent />}</QueryState>
        : <Interpretation data={overview.data} requested={false} request={() => setAi(true)} open={open} consent={repo.ai_consent} />}
    </>}</QueryState>}
    <footer className="page-footer"><GitBranch size={15} />{repo.branch ?? repo.default_branch ?? 'Local directory'}{repo.head_commit && <code>{repo.head_commit.slice(0, 10)}</code>}</footer>
  </Pane>
}
