import { useMutation, useQuery } from '@tanstack/react-query'
import type { EditorView } from '@codemirror/view'
import { ArrowRight, Braces, CornerDownRight, FileCode2, FolderOpen, GitBranch, ListTree, PanelRight, Sparkles } from 'lucide-react'
import { lazy, Suspense, useRef, useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { Schema } from '@/api/types'
import { Answer, Confidence, FileLink, Legend, Notice, Pending, QueryState, RequestError, Section, SymbolLink } from './ui'
import { basename, repoParams, sourceColumn } from './common'
import type { InspectSymbol, OpenSource, SourceLocation } from './common'
import { fileQuery } from './queries'

const CodeEditor = lazy(() => import('./code-editor'))

export function Source({ id, location, open, showPanel, openPalette }: { id: string; location?: SourceLocation; open: OpenSource; showPanel: (view: 'outline' | 'explain' | { references: number }) => void; openPalette: () => void }) {
  const file = useQuery({ ...fileQuery(id, location?.path ?? ''), enabled: !!location })
  const editor = useRef<EditorView>(null)
  const [go, setGo] = useState('')
  const definition = useMutation({
    mutationFn: async ({ line, col }: { line: number; col: number }) => unwrap(await api.GET('/api/repos/{repo_id}/definition', { params: { path: repoParams(id), query: { path: location?.path ?? '', line, col } } })),
  })
  function lookup(line: number, col: number, references: boolean) {
    definition.mutate({ line, col }, { onSuccess: (result) => {
      const only = result.candidates.length === 1 ? result.candidates[0] : undefined
      if (only?.confidence === 'confirmed') {
        if (references) showPanel({ references: only.symbol.id })
        else open({ path: only.symbol.path, start: only.symbol.start_line, end: only.symbol.end_line })
        definition.reset()
      }
    } })
  }
  function lookupCursor(references: boolean) {
    const view = editor.current
    if (!view) return
    const cursor = view.state.selection.main.head
    const line = view.state.doc.lineAt(cursor)
    lookup(line.number, sourceColumn(line.text, cursor - line.from), references)
  }
  if (!location) return <div className="empty source-empty"><FolderOpen size={30} /><h1>Source</h1><p>Choose a file in the explorer or find it in the command palette.</p><button className="btn" onClick={openPalette}>Find a file <kbd>Ctrl K</kbd></button></div>
  return <div className="source-page">
    <div className="source-toolbar"><div className="breadcrumbs mono" title={location.path}><FileCode2 size={16} />{location.path.split('/').map((part, index) => <span key={index}>{part}</span>)}</div>
      <div className="actions">
        <button className="icon-btn" title="Go to definition (F12)" aria-label="Go to definition" onClick={() => lookupCursor(false)}><CornerDownRight size={16} /></button>
        <button className="icon-btn" title="Find references (Shift+F12)" aria-label="Find references" onClick={() => lookupCursor(true)}><GitBranch size={16} /></button>
        <button className="icon-btn" title="Outline" aria-label="Outline" onClick={() => showPanel('outline')}><ListTree size={16} /></button>
        <button className="icon-btn" title="Explain file" aria-label="Explain file" onClick={() => showPanel('explain')}><Sparkles size={16} /></button>
      </div>
    </div>
    <QueryState query={file}>
      {file.data && <><div className="source-meta"><span>{file.data.language ?? "Text"} · {file.data.line_count} lines · {file.data.tier} tier{file.data.parse_status !== 'ok' ? ' · ' + file.data.parse_status : ''}</span>
        <form onSubmit={(event) => { event.preventDefault(); const line = Number(go); if (Number.isInteger(line) && line >= 1 && line <= file.data.line_count) open({ path: location.path, start: line }) }}><input type="number" min={1} max={file.data.line_count || 1} aria-label="Line number" placeholder="Line" value={go} onChange={(event) => setGo(event.target.value)} /><button className="text-link">Go <ArrowRight size={13} /></button></form>
      </div>
      {file.data.parse_error && <Notice>{file.data.parse_error}</Notice>}
      {definition.error && <Notice error>{definition.error.message}</Notice>}
      {definition.data && <div className="definition-result flow">
        <div className="actions"><strong>{definition.data.token ?? 'Definition lookup'}</strong><button className="text-link" onClick={() => definition.reset()}>Dismiss</button></div>
        {definition.data.candidates.length === 0 && <p>{definition.data.unresolved_reason ?? 'No definition found at this position.'}</p>}
        {definition.data.candidates.length > 0 && <Legend explain />}
        {definition.data.candidates.map((candidate) => <div className="actions" key={candidate.symbol.id}>
          <FileLink path={candidate.symbol.path} start={candidate.symbol.start_line} end={candidate.symbol.end_line} open={(source) => { open(source); definition.reset() }}>{candidate.symbol.qualified_name}</FileLink>
          <Confidence value={candidate.confidence} /><small>{candidate.reason}</small><button className="btn" onClick={() => { showPanel({ references: candidate.symbol.id }); definition.reset() }}>References</button>
        </div>)}
      </div>}
      {file.data.text == null ? <div className="empty"><p>Source text is unavailable for this indexed file.</p></div> : <Suspense fallback={<Pending label="Loading source editor…" />}><CodeEditor key={file.data.sha256} file={file.data} location={location} editorRef={editor} actions={{ definition: (line, col) => lookup(line, col, false), references: (line, col) => lookup(line, col, true) }} /></Suspense>}</>}
    </QueryState>
  </div>
}

function Outline({ symbols, inspect }: { symbols: Schema<'SymbolOutline'>[]; inspect: InspectSymbol }) {
  return <ul className="symbol-outline">{symbols.map((symbol) => <li key={symbol.id}><div><Braces size={13} /><SymbolLink symbol={symbol} inspect={inspect} /><small>L{symbol.start_line}</small></div>{symbol.children.length > 0 && <Outline symbols={symbol.children} inspect={inspect} />}</li>)}</ul>
}

export function SourceContext({ id, location, view, inspect, open, consent }: { id: string; location?: SourceLocation; view: 'outline' | 'explain'; inspect: InspectSymbol; open: OpenSource; consent: boolean }) {
  const file = useQuery({ ...fileQuery(id, location?.path ?? ''), enabled: !!location && view === 'outline' })
  const [level, setLevel] = useState<Schema<'Level'>>('technical')
  const explanation = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/repos/{repo_id}/explain', { params: { path: repoParams(id) }, body: { path: location?.path, level, use_cache: true } })),
  })
  if (!location) return <div className="empty"><PanelRight size={20} /><p>Select a file to see its outline.</p></div>
  if (view === 'explain') return <div className="flow">
    <p className="mono muted breakable">{location.path}</p>
    <p className="muted">Generate a cited explanation of this file.</p>
    <div className="actions"><label>Level <select value={level} onChange={(event) => setLevel(event.target.value as Schema<'Level'>)}><option value="beginner">Beginner</option><option value="technical">Technical</option></select></label><button className="btn primary" disabled={!consent || explanation.isPending} onClick={() => explanation.mutate()}><Sparkles size={15} />{explanation.isPending ? 'Explaining…' : 'Explain'}</button></div>
    {!consent && <Notice>Enable AI consent in repository Settings.</Notice>}
    {explanation.error && <RequestError error={explanation.error} />}
    {explanation.data && (explanation.data.answer ? <Answer answer={explanation.data.answer} open={open} /> : <Notice>{explanation.data.ai_error ?? explanation.data.ai_status.replaceAll('_', ' ')}</Notice>)}
  </div>
  return <QueryState query={file}><p className="mono muted">{basename(location.path)}</p>{file.data?.outline.length ? <Outline symbols={file.data.outline} inspect={inspect} /> : <p className="muted">No symbols are indexed for this file.</p>}</QueryState>
}

export function SymbolDetails({ id, symbolId, inspect, open, references, impact }: { id: string; symbolId: number; inspect: InspectSymbol; open: OpenSource; references: (symbol: number) => void; impact: (target: string) => void }) {
  const symbol = useQuery({
    queryKey: ['data', id, 'symbol', symbolId],
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/symbols/{symbol_id}', { params: { path: { ...repoParams(id), symbol_id: symbolId } }, signal })),
  })
  return <QueryState query={symbol}>{symbol.data && <div className="flow">
    <div><span className="pill">{symbol.data.kind}</span><h3 className="detail-heading mono">{symbol.data.name}</h3><p className="mono muted breakable">{symbol.data.qualified_name}</p></div>
    <FileLink path={symbol.data.path} start={symbol.data.start_line} end={symbol.data.end_line} open={open} />
    {symbol.data.signature && <pre>{symbol.data.signature}</pre>}
    {symbol.data.docstring && <p className="preserve">{symbol.data.docstring}</p>}
    <div className="actions"><button className="btn" onClick={() => references(symbolId)}>References ({symbol.data.references_count})</button><button className="btn" onClick={() => impact('symbol:' + symbolId)}>Potential impact</button></div>
    <Legend explain />
    {(['callers', 'callees', 'bases', 'subclasses'] as const).map((kind) => <Section key={kind} title={kind}>{symbol.data[kind].length ? <ul className="rows">{symbol.data[kind].map((related, index) => <li key={index}><div>{related.symbol ? <SymbolLink symbol={related.symbol} inspect={inspect} /> : related.name}<small><Confidence value={related.confidence} /></small></div>{related.path && <FileLink path={related.path} start={related.line ?? undefined} open={open} />}</li>)}</ul> : <p className="muted">None indexed.</p>}</Section>)}
    {symbol.data.unresolved_calls > 0 && <Notice>{symbol.data.unresolved_calls} unresolved calls.</Notice>}
  </div>}</QueryState>
}

export function References({ id, symbolId, open }: { id: string; symbolId: number; open: OpenSource }) {
  const [page, setPage] = useState(1)
  const refs = useQuery({
    queryKey: ['data', id, 'references', symbolId, page],
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/references', { params: { path: repoParams(id), query: { symbol_id: symbolId, page } }, signal })),
  })
  return <QueryState query={refs}>{refs.data && <div className="flow">
    <h3 className="detail-heading">{refs.data.symbol.name}</h3><p className="muted">{refs.data.total} references</p>
    {refs.data.items.length > 0 && <Legend explain />}
    <ul className="rows">{refs.data.items.map((item) => <li key={item.edge_id}><div><FileLink path={item.path} start={item.line ?? undefined} open={open} /><small>{item.edge_type} · <Confidence value={item.confidence} /></small>{item.excerpt && <pre>{item.excerpt}</pre>}</div></li>)}</ul>
    <div className="actions"><button className="btn" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button><button className="btn" disabled={page * refs.data.page_size >= refs.data.total} onClick={() => setPage(page + 1)}>Next</button></div>
  </div>}</QueryState>
}
