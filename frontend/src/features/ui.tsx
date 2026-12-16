import type { ComponentProps, ReactNode } from 'react'
import { ArrowUpRight, CircleAlert, FileCode2, LoaderCircle } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import rehypeSanitize from 'rehype-sanitize'

import { ApiError, providerAnswer } from '@/api/client'
import type { Citation, GroundedAnswer, Schema } from '@/api/types'
import { Skeleton } from '@/components/ui/skeleton'
import type { InspectSymbol, OpenSource, SourceLocation } from './common'
import { providerName, words } from './common'
import { confidences } from './graph-data'

export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <div className={error ? 'notice error' : 'notice'} role={error ? 'alert' : undefined}><CircleAlert size={16} /> <div>{children}</div></div>
}

export function Pending({ label = 'Loading…' }: { label?: string }) {
  return <output className="pending"><LoaderCircle size={16} className="spin" /> {label}</output>
}

export function LoadingSkeleton({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading-skeleton">
    <output className="sr-only">{label}</output>
    <div aria-hidden="true"><Skeleton /><Skeleton /><Skeleton /></div>
  </div>
}

export function RequestError({ error }: { error: Error }) {
  const answered = error instanceof ApiError ? providerAnswer(error.problem) : null
  if (!answered) return <Notice error>{error.message}</Notice>
  // `detail` ends by quoting the provider. The quote has its own line here instead.
  const quote = answered.message == null ? -1 : error.message.lastIndexOf(` said: "${answered.message}"`)
  const advice = quote < 0 ? error.message : error.message.slice(0, error.message.lastIndexOf(' ', quote - 1)).trimEnd()
  return <Notice error>{advice || error.message}
    <small className="provider-answer"><strong>{providerName(answered.provider)}</strong>{answered.status != null && ` · HTTP ${answered.status}`}{answered.message != null && <> · <q>{answered.message}</q></>}</small>
  </Notice>
}

export function QueryState({ query, children }: { query: { isPending: boolean; error: Error | null }; children: ReactNode }) {
  if (query.isPending) return <LoadingSkeleton />
  if (query.error) return <RequestError error={query.error} />
  return children
}

export function PageTitle({ title, detail, children }: { title: string; detail?: ReactNode; children?: ReactNode }) {
  return <header className="page-title"><div><h1>{title}</h1>{detail && <p>{detail}</p>}</div>{children && <div className="actions">{children}</div>}</header>
}

export function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return <section className="section"><header className="section-title"><h2>{title}</h2>{action}</header>{children}</section>
}

export function Pane({ children }: { children: ReactNode }) {
  return <div className="page-content">{children}</div>
}

export function FileLink({ path, start, end, open, children }: SourceLocation & { open: OpenSource; children?: ReactNode }) {
  return <button type="button" className="text-link file-link" onClick={() => open({ path, start, end })}><FileCode2 size={14} aria-hidden /> <span>{children ?? path}{start != null && <small>:{start}{end != null && end !== start ? '–' + end : ''}</small>}</span></button>
}

export function EvidenceLink({ evidence, open }: { evidence: Schema<'Evidence'>; open: OpenSource }) {
  return <FileLink path={evidence.path} start={evidence.line ?? undefined} end={evidence.end_line ?? undefined} open={open} />
}

export function SymbolLink({ symbol, inspect }: { symbol: { id: number; name: string }; inspect: InspectSymbol }) {
  return <button className="text-link mono" onClick={() => inspect(symbol.id)}>{symbol.name}<ArrowUpRight size={12} /></button>
}

export function Confidence({ value }: { value: Schema<'Confidence'> }) {
  return <span className={'confidence ' + value}><i aria-hidden />{value}</span>
}

const confidenceMeaning: Record<Schema<'Confidence'>, string> = {
  confirmed: 'one definition found through scopes and imports',
  inferred: 'a likely match from static heuristics',
  unresolved: 'no single target found',
}

/** `explain` spells the levels out, for views that list relationships as text. */
export function Legend({ explain = false }: { explain?: boolean }) {
  return <ul className="graph-legend" aria-label="Edge confidence">{confidences.map((value) => <li key={value} title={confidenceMeaning[value]}><Confidence value={value} />{explain && <small> {confidenceMeaning[value]}</small>}</li>)}</ul>
}

/** A strongly connected component: its members reach each other, in no particular order. */
export function Cycles({ items, open }: { items: Schema<'CycleSummary'>[]; open: OpenSource }) {
  return <ul className="rows">{items.map((cycle) => <li key={cycle.members.join()}><div><small>{cycle.size} files that depend on each other</small><ul className="compact">{cycle.members.map((path) => <li key={path}><FileLink path={path} open={open} /></li>)}</ul></div></li>)}</ul>
}

function safeLink(url: string) {
  try {
    return ['http:', 'https:'].includes(new URL(url).protocol) ? url : ''
  } catch {
    return ''
  }
}

function SafeAnchor({ href, children }: ComponentProps<"a">) {
  return href ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a> : <span>{children}</span>
}

export function Markdown({ children }: { children: string }) {
  return <div className="markdown"><ReactMarkdown
    skipHtml
    rehypePlugins={[rehypeSanitize]}
    allowedElements={['a', 'blockquote', 'br', 'code', 'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'li', 'ol', 'p', 'pre', 'strong', 'ul']}
    urlTransform={safeLink}
    components={{ a: SafeAnchor }}
  >{children}</ReactMarkdown></div>
}

export function Citations({ items, open }: { items: Citation[]; open: OpenSource }) {
  return <div className="citations">{items.map((citation) => <FileLink key={JSON.stringify([citation.id, citation.start_line, citation.end_line])} path={citation.path} start={citation.start_line} end={citation.end_line} open={open} />)}</div>
}

export function Answer({ answer, open, follow }: { answer: GroundedAnswer; open: OpenSource; follow?: (question: string) => void }) {
  return <div className="answer flow">
    {answer.insufficient_evidence && <Notice>The indexed source does not establish this.</Notice>}
    {(!answer.insufficient_evidence || answer.answer_markdown !== 'The indexed source does not establish this.') && <div>
      <p className="muted">Model summary · unchecked</p><Markdown>{answer.answer_markdown}</Markdown>
    </div>}
    {answer.missing && <p className="muted">{answer.missing}</p>}
    {answer.claims.length > 0 && <ul className="rows" aria-label="Claim evidence">{answer.claims.map((claim, index) => <li key={index}><div><span className="pill">{claim.validation === 'general' ? 'General knowledge' : words(claim.validation)}</span><Markdown>{claim.text}</Markdown>{claim.validation_notes.map((note) => <p className="muted" key={note}>{note}</p>)}</div><Citations items={claim.citations} open={open} /></li>)}</ul>}
    {answer.searched.length > 0 && <details><summary>What was searched</summary><ul className="compact">{answer.searched.map((item) => <li key={item}>{item}</li>)}</ul></details>}
    {follow && answer.followups.length > 0 && <div className="actions">{answer.followups.map((item) => <button className="btn" key={item} onClick={() => follow(item)}>{item}</button>)}</div>}
    <small className="muted mono">{answer.provider} / {answer.model}{answer.cached ? ' · cached' : ''}</small>
  </div>
}

export function LanguageMatrix({ languages }: { languages: Schema<'LanguageSupport'>[] }) {
  if (languages.length === 0) return <p className="muted">No matching languages in the support matrix.</p>
  return <div className="table-scroll"><table><thead><tr><th>Language</th><th>Tier</th><th>Symbols</th><th>Imports</th><th>Calls</th><th>Inheritance</th><th>Endpoints</th><th>Semantic search</th></tr></thead><tbody>
    {languages.map(({ language, tier, features, notes }) => <tr key={language} title={notes.join(" · ") || undefined}><th scope="row">{language}</th><td><span className="pill">{tier}</span></td><td>{features.symbols}</td><td>{features.imports}</td><td>{features.calls}</td><td>{features.inheritance}</td><td>{features.endpoints}</td><td>{features.semantic_search}</td></tr>)}
  </tbody></table></div>
}

const colors = ['#91edbd', '#77a9ee', '#c5a6f2', '#efc77d', '#f294a6', '#8aaeb9']

export function LanguageBar({ languages }: { languages: Schema<'LanguageStat'>[] }) {
  const total = languages.reduce((sum, language) => sum + language.loc, 0)
  return total > 0 && <div className="language-distribution">
    <div className="language-bar" aria-hidden>{languages.map((language, index) => language.loc > 0 && <span key={language.language} style={{ background: colors[index % colors.length], flexGrow: language.loc }} />)}</div>
    <div className="language-legend">{languages.map((language, index) => <span key={language.language}><i style={{ background: colors[index % colors.length] }} />{language.language} <small>{Math.round((language.loc / total) * 100)}%</small></span>)}</div>
  </div>
}

