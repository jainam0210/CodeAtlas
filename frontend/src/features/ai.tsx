import { Dialog } from '@base-ui/react/dialog'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, Bookmark, Check, KeyRound, ShieldCheck, Sparkles, Square, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { ApiError, api, unwrap } from '@/api/client'
import { streamEvents } from '@/api/sse'
import type { AskEvent, GroundedAnswer, RepoDetail, Schema } from '@/api/types'
import { useRepoAi } from './consent'
import { languageQuery, providersQuery, settingsQuery } from './queries'
import { RepositoryActions } from './repositories'
import { reportRequestFailure } from './request-errors'
import { SemanticIndexingNotice } from './semantic-notice'
import type { SemanticIndexing } from './semantic-state'
import { formatNumber, providerName, repoParams, searchModes, words } from './common'
import { Answer, Citations, LanguageMatrix, Notice, PageTitle, Pane, Pending, QueryState, RequestError, Section } from './ui'
import type { OpenSource } from './common'

export function ConsentControl({ repo }: { repo: RepoDetail }) {
  const { id } = repo
  const { provider, model, granted, needsReconsent, checking, error } = useRepoAi(repo)
  const client = useQueryClient()
  const settings = useQuery(settingsQuery)
  const embedding = settings.data?.embeddings
  const embeddingGrant = repo.ai_consent_status.embedding_model_grant
  const [embeddingApproval, setEmbeddingApproval] = useState<string>()
  const embeddingModel = provider && embedding?.provider === "gemini" ? embedding.model : undefined
  const embeddingDialog = !!embeddingModel && embeddingApproval === embeddingModel
  const [approval, setApproval] = useState<{ provider: Schema<'ProviderName'>; model?: string }>()
  const confirm = !!provider && approval?.provider === provider && approval.model === model
  // Says what happens to sent excerpts, so consent cannot be given before it is shown.
  const providers = useQuery({ ...providersQuery, enabled: confirm })
  const notice = providers.data?.providers.find((item) => item.name === provider)?.data_notice
  const consent = useMutation({
    mutationFn: async (body: Schema<'ConsentRequest'>) => unwrap(await api.POST('/api/repos/{repo_id}/consent', { params: { path: repoParams(id) }, body })),
    onSuccess: (result) => {
      client.setQueryData<RepoDetail>(['repo', id], (previous) => previous && {
        ...previous, ai_consent: result.ai_consent_status.granted, ai_consent_status: result.ai_consent_status,
      })
      setApproval(undefined)
      setEmbeddingApproval(undefined)
      return client.invalidateQueries({ queryKey: ['repo', id] })
    },
  })
  return <div className="flow">
    <div className="consent-control"><ShieldCheck size={19} /><div><strong>AI consent</strong><p className="muted">{provider ? `Allow ${provider} to receive selected code excerpts for ${repo.name}.` : `Manage consent for ${repo.name}.`}</p></div>
      <button className={'switch' + (granted ? ' enabled' : '')} type="button" role="switch" aria-label="AI consent" aria-checked={granted}
        disabled={consent.isPending || checking || !provider} onClick={() => {
          if (!provider) return
          consent.reset()
          if (granted) consent.mutate({ granted: false, provider })
          else setApproval({ provider, model })
        }}><span /></button>
    </div>
    {checking && <Pending label="Checking AI consent…" />}
    {error && <RequestError error={error} />}
    {!checking && !error && needsReconsent && <Notice>{repo.ai_consent_status.detail}</Notice>}
    {!checking && !error && !provider && <p className="muted">Choose an AI provider in Settings to grant consent.</p>}
    {consent.error && !confirm && !embeddingDialog && <RequestError error={consent.error} />}
    {(embeddingModel || embeddingGrant) && <div className="consent-control">
      <ShieldCheck size={19} /><div><strong>Gemini embedding consent</strong><p className="muted">Allow Google to receive repository code in bulk and semantic search queries.</p></div>
      {embeddingGrant && <button className="btn" disabled={consent.isPending} onClick={() => consent.mutate({ granted: false, provider: 'gemini', embeddings: true })}>Revoke {embeddingGrant}</button>}
      {embeddingModel && embeddingModel !== embeddingGrant && <button className="btn" disabled={consent.isPending} onClick={() => { consent.reset(); setEmbeddingApproval(embeddingModel) }}>Review Gemini embedding consent</button>}
    </div>}
    <Dialog.Root open={embeddingDialog} onOpenChange={(open) => { if (!open) setEmbeddingApproval(undefined) }}><Dialog.Portal><Dialog.Backdrop className="dialog-backdrop" /><Dialog.Popup className="dialog">
      <div className="dialog-header"><Dialog.Title>Allow Gemini embeddings for {repo.name}?</Dialog.Title><Dialog.Close className="icon-btn" aria-label="Close"><X size={17} /></Dialog.Close></div>
      <Dialog.Description>Indexing and refresh send all eligible code chunks in batches to Google. Semantic and hybrid searches send your query to Google. The model is {embeddingModel}. Google may use free-tier requests to improve its products.</Dialog.Description>
      {consent.error && <RequestError error={consent.error} />}
      <div className="actions"><Dialog.Close className="btn">Cancel</Dialog.Close><button className="btn primary" disabled={consent.isPending || !embeddingDialog} onClick={() => consent.mutate({ granted: true, provider: 'gemini', model: embeddingModel, embeddings: true })}>Allow bulk embedding and queries</button></div>
    </Dialog.Popup></Dialog.Portal></Dialog.Root>
    <Dialog.Root open={confirm} onOpenChange={(open) => { if (!open) setApproval(undefined) }}><Dialog.Portal><Dialog.Backdrop className="dialog-backdrop" /><Dialog.Popup className="dialog">
      <div className="dialog-header"><Dialog.Title>Allow AI for {repo.name}?</Dialog.Title><Dialog.Close className="icon-btn" aria-label="Close"><X size={17} /></Dialog.Close></div>
      <Dialog.Description>CodeAtlas will send selected code excerpts to the provider below when you request AI features. You can revoke consent in Settings.</Dialog.Description>
      <dl className="detail-list"><div><dt>Provider</dt><dd>{provider}</dd></div><div><dt>Model</dt><dd className="mono">{model}</dd></div></dl>
      <p className="muted">The full repository stays local.</p>
      {notice && <p>{notice}</p>}
      {providers.isPending && confirm && <Pending label="Loading the provider's data notice…" />}
      {providers.error && <RequestError error={providers.error} />}
      {consent.error && <RequestError error={consent.error} />}
      <div className="actions"><Dialog.Close className="btn">Cancel</Dialog.Close><button className="btn primary" disabled={consent.isPending || checking || !confirm || !notice} onClick={() => consent.mutate({ granted: true, provider, model })}>Allow selected excerpts</button></div>
    </Dialog.Popup></Dialog.Portal></Dialog.Root>
  </div>
}

type Exchange = { question: string; answer?: GroundedAnswer; saveProof?: string | null; draft: string; context?: Extract<AskEvent, { type: 'context' }>; error?: Error; stopped?: boolean; savedId?: number }

export function Ask({ repo, semantic, open }: { repo: RepoDetail; semantic?: SemanticIndexing; open: OpenSource }) {
  const { id } = repo
  const { granted } = useRepoAi(repo)
  const [question, setQuestion] = useState('')
  const [exchanges, setExchanges] = useState<Exchange[]>([])
  const [running, setRunning] = useState(false)
  const [view, setView] = useState<'ask' | 'saved'>('ask')
  const controller = useRef<AbortController>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const client = useQueryClient()
  const saved = useQuery({
    queryKey: ['data', id, 'saved'],
    enabled: view === 'saved',
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/saved-answers', { params: { path: repoParams(id) }, signal })),
  })
  const save = useMutation({
    mutationFn: async ({ body }: { index: number; body: Schema<'SaveAnswerRequest'> }) => unwrap(await api.POST('/api/repos/{repo_id}/saved-answers', { params: { path: repoParams(id) }, body })),
    onSuccess: (result, { index }) => {
      setExchanges((previous) => previous.map((item, position) => position === index ? { ...item, savedId: result.id } : item))
      return client.invalidateQueries({ queryKey: ['data', id, 'saved'] })
    },
  })
  const remove = useMutation({
    mutationFn: async (answer_id: number) => {
      const result = await api.DELETE('/api/repos/{repo_id}/saved-answers/{answer_id}', { params: { path: { ...repoParams(id), answer_id } } })
      if (!result.response.ok) unwrap(result)
    },
    onSuccess: (_result, answerId) => {
      setExchanges((previous) => previous.map((item) => item.savedId === answerId ? { ...item, savedId: undefined } : item))
      return client.invalidateQueries({ queryKey: ['data', id, 'saved'] })
    },
  })
  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => { if (running && exchanges.length) scroll.current?.scrollIntoView?.({ block: 'nearest' }) }, [exchanges, running])

  async function submit(value: string) {
    const text = value.trim()
    if (!text || !granted || controller.current) return
    const request = new AbortController()
    controller.current = request
    setQuestion('')
    setRunning(true)
    setExchanges((previous) => [...previous, { question: text, draft: '' }])
    const update = (fn: (exchange: Exchange) => Exchange) => setExchanges((previous) => previous.map((exchange, index) => index === previous.length - 1 ? fn(exchange) : exchange))
    let complete = false
    try {
      for await (const event of streamEvents<AskEvent>(`/api/repos/${encodeURIComponent(id)}/ask`, {
        method: 'POST', body: { question: text, level: 'technical', use_cache: true } satisfies Schema<'AskRequest'>, signal: request.signal,
      })) {
        if (complete) continue
        if (event.type === 'context') update((exchange) => ({ ...exchange, context: event }))
        if (event.type === 'delta') update((exchange) => ({ ...exchange, draft: exchange.draft + event.text }))
        if (event.type === 'error') throw new ApiError(event.problem)
        if (event.type === 'final') {
          update((exchange) => ({ ...exchange, answer: event.answer, saveProof: event.save_proof }))
          complete = true
          // Read through EOF so finishing an answer does not cancel its HTTP response.
        }
      }
      if (!complete && !request.signal.aborted) throw new Error('The stream ended before the validated answer arrived.')
      if (!complete && request.signal.aborted) update((exchange) => ({ ...exchange, stopped: true }))
    } catch (error) {
      if (complete) return
      if (request.signal.aborted) update((exchange) => ({ ...exchange, stopped: true }))
      else {
        const failure = error instanceof Error ? error : new Error(String(error))
        reportRequestFailure(failure)
        update((exchange) => ({ ...exchange, error: failure }))
      }
    } finally {
      controller.current = null
      setRunning(false)
    }
  }

  return <Pane>
    <PageTitle title="Ask" detail="Ask questions about the indexed source and follow citations back to the code." />
    <div className="segmented"><button className={view === 'ask' ? 'active' : ''} onClick={() => setView('ask')}><Sparkles size={15} /> Conversation</button><button className={view === 'saved' ? 'active' : ''} onClick={() => setView('saved')}><Bookmark size={15} /> Saved answers</button></div>
    {view === 'ask' ? <>
      {semantic && <SemanticIndexingNotice state={semantic}>{semantic.partial ? 'Excerpts for an answer may miss some semantic matches until it finishes.' : 'Until it finishes, excerpts for an answer come from keyword, symbol and graph matches.'}</SemanticIndexingNotice>}
      {!granted && <Section title="Repository consent"><ConsentControl repo={repo} /></Section>}
      {exchanges.length === 0 && granted && <div className="empty ask-empty"><Sparkles size={25} /><p>Ask about a file, a symbol, or an execution path.</p></div>}
      {exchanges.map((exchange, index) => <article className="exchange flow" key={index}>
        <h2>{exchange.question}</h2>
        {exchange.context && <details><summary>Retrieved context · {exchange.context.items.length} excerpts</summary><Citations items={exchange.context.items.map((item) => item.citation)} open={open} />{exchange.context.graph_summary && <p className="muted">{exchange.context.graph_summary}</p>}</details>}
        {exchange.error && <RequestError error={exchange.error} />}
        {exchange.stopped && <Notice>Generation stopped before citation validation.</Notice>}
        {exchange.answer ? <><Answer answer={exchange.answer} open={open} follow={(value) => setQuestion(value)} />
          <button className="btn" disabled={save.isPending || exchange.savedId != null} onClick={() => exchange.answer && save.mutate({ index, body: { question: exchange.question, answer: exchange.answer, save_proof: exchange.saveProof } })}>
            {exchange.savedId != null ? <><Check size={15} /> Saved</> : <><Bookmark size={15} /> Save answer</>}
          </button></> : exchange.draft && <div className="draft preserve"><small>{exchange.error || exchange.stopped ? 'Unvalidated draft' : 'Streaming · awaiting citation validation'}</small><p>{exchange.draft}</p></div>}
      </article>)}
      {save.error && <RequestError error={save.error} />}
      <div ref={scroll} />
      <form className="ask-form" onSubmit={(event) => { event.preventDefault(); void submit(question) }}>
        <textarea aria-label="Question" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question about this repository…" rows={3} maxLength={4000} required onKeyDown={(event) => {
          if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); void submit(question) }
        }} />
        <div className="ask-actions"><small className="muted"><kbd>Ctrl Enter</kbd> to send</small>
          {running ? <button type="button" className="btn" onClick={() => controller.current?.abort()}><Square size={14} /> Stop</button> :
            <button className="btn primary" disabled={!question.trim() || !granted}>Send <ArrowUp size={17} /></button>}</div>
      </form>
      {running && <Pending label="Reading answer stream…" />}
    </> : <QueryState query={saved}>{saved.data && <div className="flow">
      {saved.data.items.length === 0 && <p className="muted">No answers saved for this repository.</p>}
      {remove.error && <RequestError error={remove.error} />}
      {saved.data.items.map((item) => <details key={item.id}><summary>{item.question}</summary><div className="flow"><Answer answer={item.answer} open={open} /><button className="btn danger" disabled={remove.isPending} onClick={() => remove.mutate(item.id)}><Trash2 size={15} /> Remove saved answer</button></div></details>)}
    </div>}</QueryState>}
  </Pane>
}

function ModelField({ label, value, choices, change }: { label: string; value: string; choices: Schema<'ModelOption'>[]; change: (value: string) => void }) {
  const [custom, setCustom] = useState(false)
  const standard = !custom && choices.some((choice) => choice.id === value)
  return <div className="model-field">
    {choices.length > 0 && <label>{label}<select value={standard ? value : ''} onChange={(event) => {
      setCustom(!event.target.value)
      change(event.target.value)
    }}>
      {choices.map(({ id, free_tier, available }) => <option key={id} value={id}>{id}{free_tier ? ' · Free tier' : ''}{available === false ? ' · Not offered for this key' : ''}</option>)}
      <option value="">Custom model…</option>
    </select></label>}
    {!standard && <label>{choices.length ? 'Custom ' + label.toLowerCase() : label}<input className="mono" value={value} onChange={(event) => change(event.target.value)} required /></label>}
  </div>
}

function SettingsForm({ initial, providers }: { initial: Schema<'Settings'>; providers: Schema<'ProvidersResponse'> }) {
  const [provider, setProvider] = useState(initial.ai.provider)
  const [models, setModels] = useState(initial.ai.models)
  const [budgets, setBudgets] = useState(initial.ai.context_token_budgets)
  const [embedding, setEmbedding] = useState(initial.embeddings)
  const [search, setSearch] = useState(initial.search)
  const client = useQueryClient()
  const update = useMutation({
    mutationFn: async (body: Schema<'SettingsUpdate'>) => unwrap(await api.PUT('/api/settings', { body })),
    onSuccess: (value) => {
      const previous = client.getQueryData<Schema<'Settings'>>(['settings'])
      setProvider(value.ai.provider)
      setModels(value.ai.models)
      setBudgets(value.ai.context_token_budgets)
      client.setQueryData(['settings'], value)
      if (value.ai.provider !== previous?.ai.provider) void client.invalidateQueries({ queryKey: ['repo'] })
      void client.invalidateQueries({ queryKey: ['providers'] })
      void client.invalidateQueries({ queryKey: ['data'], predicate: (query) => query.queryKey[2] === 'search' })
    },
  })
  const active = providers.providers.find((item) => item.name === provider)
  const modelChoices = (active?.available_models ?? []).toSorted((a, b) => Number(b.free_tier) - Number(a.free_tier))
  const answerChoice = provider && modelChoices.find((item) => item.id === models[provider].answer)
  const embeddingChoices = providers.embeddings.find((item) => item.name === embedding.provider)?.models ?? []
  return <form className="flow" onSubmit={(event) => {
    event.preventDefault()
    update.mutate({ ai: provider ? { provider, models, context_token_budgets: { [provider]: budgets[provider] ?? 0 } } : { disable_provider: true, models }, embeddings: embedding, search })
  }}>
    <Section title="Provider and models">
      <div className="filter-row"><label>Active provider<select value={provider ?? ''} onChange={(event) => setProvider((event.target.value || null) as Schema<'ProviderName'> | null)}><option value="">None</option>{providers.providers.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}</select></label>
        {provider && <ModelField key={provider} label="Answer model" choices={modelChoices} value={models[provider].answer}
          change={(value) => setModels((current) => ({ ...current, [provider]: { ...current[provider], answer: value } }))} />}
        {provider && <label>Context limit (tokens)<input type="number" min={1} max={200_000} placeholder={`General limit: ${initial.ai.context_token_budget}`} value={budgets[provider] || ''}
          onChange={(event) => setBudgets((current) => ({ ...current, [provider]: Number(event.target.value) }))} /></label>}
      </div>
      {active && active.name !== 'mock' && <p className="muted">{active.models_source === 'live' ? `Models checked against ${providerName(active.name)} for your key.` : 'Built-in model list, not checked against the provider.'}{active.models_error && ' ' + active.models_error}</p>}
      {answerChoice && <p className="muted">The estimated input budget for {answerChoice.id} is {formatNumber(answerChoice.context_token_budget)} tokens. The answer model also handles JSON repair. Leave the limit empty to use the general setting.</p>}
      <p className="muted">Set provider keys in the operating system keyring or environment before starting CodeAtlas.</p>
      <ul className="rows">{providers.providers.map((item) => <li key={item.name}><div className="actions"><KeyRound size={15} /><strong>{item.name}</strong>{item.name !== 'mock' && <code>{item.name.toUpperCase()}_API_KEY</code>}</div><span className="pill">{item.configured ? 'Configured' : 'Key required'}{item.key_source ? ' · ' + item.key_source : ''}</span></li>)}</ul>
    </Section>
    <Section title="Embeddings and search">
      <div className="filter-row"><label>Embedding provider<select value={embedding.provider} onChange={(event) => {
        const value = event.target.value as Schema<'EmbeddingProviderName'>
        setEmbedding({ ...embedding, provider: value, model: providers.embeddings.find((item) => item.name === value)?.models[0] ?? '' })
      }}>{providers.embeddings.map((item) => <option key={item.name} value={item.name} disabled={!item.available}>{item.name}{item.external ? ' · external' : ''}</option>)}</select></label>
        <label>Embedding model<input list="embedding-models" value={embedding.model} onChange={(event) => setEmbedding({ ...embedding, model: event.target.value })} required /></label>
        <datalist id="embedding-models">{embeddingChoices.map((model) => <option key={model} value={model}>{model}</option>)}</datalist>
        <label>Default search mode<select value={search.default_mode} onChange={(event) => setSearch({ ...search, default_mode: event.target.value as Schema<'SearchMode'> })}>{searchModes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      </div>
      <label className="check"><input type="checkbox" checked={search.exclude_secrets_from_search} onChange={(event) => setSearch({ ...search, exclude_secrets_from_search: event.target.checked })} /> Exclude secret-like files from local search</label>
    </Section>
    {update.error && <RequestError error={update.error} />}
    <div className="actions"><button className="btn primary" disabled={update.isPending}>Save settings</button>{update.isSuccess && <output className="accent">Settings saved</output>}</div>
  </form>
}

export function Settings({ repo, light, setLight }: { repo?: RepoDetail; light: boolean; setLight: (light: boolean) => void }) {
  const config = useQuery(settingsQuery)
  const providers = useQuery(providersQuery)
  const languages = useQuery(languageQuery)
  const usage = useQuery({
    queryKey: ['usage', repo?.id],
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/usage', { params: { query: { repo_id: repo?.id } }, signal })),
  })
  return <Pane>
    <PageTitle title="Settings" detail="Appearance, language support, and local AI configuration." />
    <Section title="Appearance"><label className="inline-field">Theme <select value={light ? 'light' : 'dark'} onChange={(event) => setLight(event.target.value === 'light')}><option value="dark">Dark</option><option value="light">Light</option></select></label></Section>
    {repo && <Section title="Repository"><ConsentControl repo={repo} /><RepositoryActions repo={repo} /></Section>}
    <QueryState query={config}><QueryState query={providers}>{config.data && providers.data && <SettingsForm initial={config.data} providers={providers.data} />}</QueryState></QueryState>
    <Section title="Language support"><QueryState query={languages}>{languages.data && <LanguageMatrix languages={languages.data.languages} />}</QueryState></Section>
    <Section title="AI usage"><QueryState query={usage}>{usage.data && <>
      <div className="actions"><span className="pill">{usage.data.totals.requests} requests</span><span className="pill">{usage.data.totals.cached_requests} cached</span><span className="pill">{usage.data.totals.input_tokens} reported input tokens</span><span className="pill">{usage.data.totals.output_tokens} output tokens</span>{!!usage.data.totals.unknown_embedding_input_requests && <span className="pill">Input unknown for {usage.data.totals.unknown_embedding_input_requests} embedding requests</span>}</div>
      {([['By provider', usage.data.by_provider, 'provider', 'model'], ['By repository', usage.data.by_repo, 'repo_name', 'repo_id'], ['By day', usage.data.by_day, 'day', 'provider']] as const).map(([label, rows, primary, secondary]) => <details key={label}><summary>{label}</summary><ul className="rows">{rows.map((row, index) => <li key={index}><span>{String(Reflect.get(row, primary))} <small className="mono muted">{String(Reflect.get(row, secondary))}</small></span><span>{row.requests} requests · {row.failed_requests} failed · {row.input_tokens + row.output_tokens} reported tokens{row.unknown_embedding_input_requests ? ` · input unknown for ${row.unknown_embedding_input_requests} embedding requests` : ""}</span></li>)}</ul></details>)}
    </>}</QueryState></Section>
    <Section title="Keyboard shortcuts"><ul className="shortcut-list"><li>Command palette <kbd>Ctrl K</kbd></li><li>Jump to a page <kbd>G</kbd> then its shortcut</li><li>Close active panel <kbd>Esc</kbd></li><li>Go to definition <kbd>F12</kbd></li><li>Find references <kbd>Shift F12</kbd></li></ul></Section>
  </Pane>
}

export function AiResult({ result, open }: { result: { ai_status: Schema<'AiStatus'>; ai_error: string | null; answer?: GroundedAnswer | null; feedback?: GroundedAnswer | null }; open: OpenSource }) {
  const answer = result.answer ?? result.feedback
  return answer ? <Answer answer={answer} open={open} /> : <Notice>{result.ai_error ?? words(result.ai_status)}</Notice>
}
