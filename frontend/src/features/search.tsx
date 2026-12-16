import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Search as SearchIcon } from 'lucide-react'
import { useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { RepoDetail, Schema } from '@/api/types'
import { FileLink, Notice, PageTitle, Pane, QueryState, SymbolLink } from './ui'
import { repoParams, searchModes, words } from './common'
import type { InspectSymbol, OpenSource } from './common'
import { settingsQuery } from './queries'
import { SemanticIndexingNotice } from './semantic-notice'
import type { SemanticIndexing } from './semantic-state'

function Snippet({ item }: { item: Schema<'SearchResult'> }) {
  return <pre className="search-snippet">{(item.snippet ?? '').split('\n').map((line, index) => {
    const number = (item.snippet_start_line ?? item.start_line ?? 1) + index
    const ranges = item.highlights.filter((range) => range.line === number).sort((a, b) => a.start_col - b.start_col)
    let cursor = 0
    return <span className="snippet-line" key={number}><span className="snippet-number">{number}</span><span>{ranges.map((range, rangeIndex) => {
      const from = Math.max(cursor, range.start_col)
      const before = line.slice(cursor, from)
      cursor = Math.max(from, range.end_col)
      return <span key={rangeIndex}>{before}<mark>{line.slice(from, cursor)}</mark></span>
    })}{line.slice(cursor)}</span></span>
  })}</pre>
}

export function SearchPage({ repo, semantic, open, inspect }: { repo: RepoDetail; semantic?: SemanticIndexing; open: OpenSource; inspect: InspectSymbol }) {
  const id = repo.id
  const settings = useQuery(settingsQuery)
  const [preferredMode, setMode] = useState<Schema<'SearchMode'>>()
  const mode = preferredMode ?? settings.data?.search.default_mode ?? 'keyword'
  const [input, setInput] = useState('')
  const [lang, setLang] = useState('')
  const [path, setPath] = useState('')
  const [request, setRequest] = useState({ q: '', lang: '', path: '', page: 1, mode: 'keyword' as Schema<'SearchMode'> })
  const results = useQuery({
    queryKey: ['data', id, 'search', request],
    enabled: !!request.q,
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/search', { params: { path: repoParams(id), query: { q: request.q, mode: request.mode, lang: request.lang ? [request.lang] : undefined, path: request.path || undefined, page: request.page, page_size: 20 } }, signal })),
  })
  const defaultNeedsVectors = !preferredMode && mode !== 'keyword' && mode !== 'symbol'
  const submittedMode = defaultNeedsVectors && !repo.capabilities.semantic_search ? 'keyword' : mode
  const usesSemantic = (mode !== 'keyword' && mode !== 'symbol') || (request.q && request.mode !== 'keyword' && request.mode !== 'symbol')
  const semanticReason = repo.capabilities.semantic_reason ?? (!semantic && !repo.capabilities.semantic_search ? 'Semantic search is unavailable for this index.' : null)
  return <Pane>
    <PageTitle title="Search" detail="Find indexed code, identifiers, and related implementations." />
    <div className="segmented" aria-label="Search mode">{searchModes.map(([value, label]) => <button key={value} aria-pressed={mode === value} className={mode === value ? 'active' : ''} onClick={() => setMode(value)}>{label}</button>)}</div>
    {semantic && <SemanticIndexingNotice state={semantic}>{semantic.partial ? 'Semantic and hybrid results may be incomplete until it finishes.' : 'Keyword and symbol search are ready. Hybrid modes use only those until it finishes.'}</SemanticIndexingNotice>}
    {usesSemantic && semanticReason && !results.data?.notice?.includes(semanticReason) && <Notice>{semanticReason}</Notice>}
    <form className="flow" onSubmit={(event) => { event.preventDefault(); setRequest({ q: input.trim(), lang, path: path.trim(), page: 1, mode: submittedMode }) }}>
      <div className="search-form"><label className="field-with-icon"><SearchIcon size={18} /><input aria-label="Search repository" placeholder={mode === 'symbol' ? 'Search for a symbol…' : 'Search the repository…'} value={input} onChange={(event) => setInput(event.target.value)} maxLength={500} required /></label><button className="btn primary">Search <ArrowRight size={15} /></button></div>
      <div className="filter-row"><label>Language<select value={lang} onChange={(event) => setLang(event.target.value)}><option value="">All languages</option>{repo.stats?.languages.map((item) => <option key={item.language}>{item.language}</option>)}</select></label><label>Path glob<input value={path} onChange={(event) => setPath(event.target.value)} maxLength={4096} placeholder="e.g. backend/**" /></label></div>
    </form>
    {request.q ? <QueryState query={results}>{results.data && <>
      {results.data.notice && <Notice>{results.data.notice}</Notice>}
      <p className="muted">{results.data.total} results · {results.data.took_ms} ms{results.data.mode !== mode && ` · ${searchModes.find(([value]) => value === results.data.mode)?.[1]} search`}</p>
      {results.data.items.length === 0 && <div className="empty"><SearchIcon size={22} /><p>No results for “{request.q}”.</p></div>}
      <div className="flow">{results.data.items.map((item, index) => <article className="result-card" key={index}>
        <div className="result-head"><FileLink path={item.path} start={item.start_line ?? undefined} end={item.end_line ?? undefined} open={open} /><span className="pill">{item.language}</span></div>
        {item.symbol && <SymbolLink symbol={item.symbol} inspect={inspect} />}
        {item.snippet != null && <Snippet item={item} />}
        <details><summary>Ranking signals</summary><div className="actions">{Object.entries(item.signals).filter(([, value]) => value != null).map(([signal, value]) => <span className="pill" key={signal}>{words(signal)} {typeof value === 'number' ? Number(value.toPrecision(4)) : value}</span>)}</div></details>
      </article>)}</div>
      {results.data.total > results.data.page_size && <div className="actions"><button className="btn" disabled={request.page === 1} onClick={() => setRequest({ ...request, page: request.page - 1 })}>Previous</button><span className="muted">Page {request.page}</span><button className="btn" disabled={request.page * results.data.page_size >= results.data.total} onClick={() => setRequest({ ...request, page: request.page + 1 })}>Next</button></div>}
    </>}</QueryState> : <div className="empty"><SearchIcon size={24} /><p>Enter a query to search indexed source.</p></div>}
  </Pane>
}
