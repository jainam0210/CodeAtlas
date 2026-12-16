/**
 * MSW request handlers: one per OpenAPI operation, answering from the fixture repository.
 * `handlers.test.ts` fails if an operation in openapi.json has no handler here.
 *
 * MSW runs only in tests and `make dev-mock`; the app talks to the real backend otherwise.
 */
import { HttpResponse, delay, http } from 'msw'

import type { AskEvent, ExportEnvelope, JobEvent, Schema } from '@/api/types'

import { askEvents, consentResponse, explainResponse, savedAnswers } from './fixtures/ai'
import {
  LOCAL_REPO_ID,
  NOW,
  REPO_ID,
  SYMBOLS,
  fileByPath,
  symbolById,
  symbolRef,
} from './fixtures/base'
import { exportJson, exportMarkdown } from './fixtures/exports'
import { callGraph, callPaths, graphResponse, impactResponse, metricsResponse } from './fixtures/graph'
import {
  activity,
  architectureResponse,
  cochange,
  gitHistory,
  hotspots,
  overviewResponse,
} from './fixtures/insights'
import {
  gradeResponse,
  interviewResponse,
  learningResponse,
  progressResponse,
} from './fixtures/learning'
import { applySettingsUpdate, languages, providers, settings, usage } from './fixtures/meta'
import {
  consentStatus,
  finishedJob,
  jobEventSequence,
  localRepoDetail,
  makeJob,
  repoDetail,
  repoSummaries,
} from './fixtures/repos'
import { searchResults } from './fixtures/search'
import {
  buildTree,
  definitionAt,
  fileContent,
  referencesTo,
  symbolDetail,
  symbolSummary,
} from './fixtures/source'

const LATENCY_MS = import.meta.env.MODE === 'test' ? 0 : 120
const SSE_STEP_MS = import.meta.env.MODE === 'test' ? 0 : 90
const API = '*/api'
const EMBEDDING_PENDING = 'Embeddings are still being computed; every other feature works already.'

// ---------------------------------------------------------------------------------------
// Mutable mock state (reset between tests)
// ---------------------------------------------------------------------------------------
interface MockState {
  repos: Schema<'RepoSummary'>[]
  details: Map<string, Schema<'RepoDetail'>>
  jobs: Map<number, Schema<'Job'>>
  nextJobId: number
  settings: Schema<'Settings'>
  saved: Map<string, Schema<'SavedAnswer'>[]>
  issuedAnswers: Map<string, string>
  ratings: Map<string, Map<string, number>>
  progress: Map<string, Map<string, Schema<'ProgressResponse'>>>
}

function initialState(): MockState {
  return {
    repos: structuredClone(repoSummaries),
    details: new Map([
      [REPO_ID, structuredClone(repoDetail)],
      [LOCAL_REPO_ID, structuredClone(localRepoDetail)],
    ]),
    jobs: new Map([[finishedJob.id, structuredClone(finishedJob)]]),
    nextJobId: 10,
    settings: structuredClone(settings),
    saved: new Map([[REPO_ID, structuredClone(savedAnswers)]]),
    issuedAnswers: new Map(),
    ratings: new Map(),
    progress: new Map(),
  }
}

let state = initialState()

export function resetMockState(): void {
  state = initialState()
}

// ---------------------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------------------
function problem(status: number, detail: string, slug?: string, extra: Record<string, unknown> = {}) {
  const body: Schema<'Problem'> = {
    type: slug ? `https://codeatlas.local/problems/${slug}` : 'about:blank',
    title: { 400: 'Bad request', 403: 'Forbidden', 404: 'Not found', 409: 'Conflict', 422: 'Unprocessable request' }[status] ?? 'Error',
    status,
    detail,
    instance: null,
    ...extra,
  }
  return HttpResponse.json(body, { status, headers: { 'Content-Type': 'application/problem+json' } })
}

function repoOr404(repoId: string) {
  const detail = state.details.get(repoId)
  return detail ?? problem(404, `Repository '${repoId}' was not found.`, 'repo-not-found')
}

function hasConsent(repoId: string): boolean {
  return state.details.get(repoId)?.ai_consent_status.granted ?? false
}

function aiStatus(repo: Schema<'RepoDetail'>, requested: boolean): Schema<'AiStatus'> {
  if (!requested) return 'not_requested'
  if (!state.settings.ai.provider) return 'no_provider'
  return hasConsent(repo.id) ? 'ready' : 'no_consent'
}

/** Re-evaluate consent against the active provider after it or the grants changed. */
function updateConsent(detail: Schema<'RepoDetail'>, grants = detail.ai_consent_status.grants): void {
  const active = state.settings.ai.provider
  detail.ai_consent_status = { ...consentStatus(active, grants), embedding_model_grant: detail.ai_consent_status.embedding_model_grant }
  detail.ai_consent = active ? detail.ai_consent_status.granted : grants.length > 0
}

function sse(events: (JobEvent | AskEvent)[], onEvent?: (event: JobEvent | AskEvent) => void): HttpResponse<ReadableStream> {
  const encoder = new TextEncoder()
  const iterator = events.values()
  let cancelled = false
  const stream = new ReadableStream({
    async pull(controller) {
      if (SSE_STEP_MS) await delay(SSE_STEP_MS)
      if (cancelled) return
      const { value: event, done } = iterator.next()
      if (done) controller.close()
      else {
        onEvent?.(event)
        controller.enqueue(encoder.encode(`event: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`))
      }
    },
    cancel() { cancelled = true },
  })
  return new HttpResponse(stream, {
    headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' },
  })
}

function completeJob(mock: MockState, finished: Schema<'Job'>) {
  const repo = mock.details.get(finished.repo_id)
  if (!repo || repo.active_job_id !== finished.id) return
  mock.jobs.set(finished.id, finished)
  const summary = mock.repos.find((item) => item.id === repo.id)
  const ready = {
    status: 'ready' as const,
    error: null,
    default_branch: repo.source_kind === 'url' ? repo.branch ?? repoDetail.default_branch : repo.default_branch,
    head_commit: finished.commit,
  }
  if (summary) Object.assign(summary, ready)
  Object.assign(repo, ready, {
    stats: structuredClone(repoDetail.stats), active_job_id: null, last_run: finished,
    capabilities: { ...repo.capabilities, semantic_search: true, semantic_reason: null },
  })
}

/** The backend publishes everything but embeddings before its last phase starts. */
function publishStructure(mock: MockState, repo: Schema<'RepoDetail'>) {
  const summary = mock.repos.find((item) => item.id === repo.id)
  if (summary) summary.status = 'ready'
  repo.status = 'ready'
  repo.stats ??= structuredClone(repoDetail.stats)
  if (!repo.capabilities.semantic_search) repo.capabilities.semantic_reason = EMBEDDING_PENDING
}

function startJob(repo: Schema<'RepoDetail'>, job: Schema<'Job'>) {
  const mock = state
  mock.jobs.set(job.id, job)
  repo.active_job_id = job.id
  const summary = mock.repos.find((item) => item.id === repo.id)
  if (summary) summary.status = 'indexing'
  repo.status = 'indexing'
  const events = jobEventSequence(job.id, repo.id, job.kind, repo.source_kind === 'url')
  events.forEach((event, index) => {
    setTimeout(() => {
      if (repo.active_job_id !== job.id || !mock.details.has(repo.id)) return
      if (event.type === 'phase' || event.type === 'progress') {
        job.phase = event.progress.phase
        job.progress = event.progress
        if (event.progress.phase === 'embed') publishStructure(mock, repo)
      }
      if (event.type === 'file_error') job.errors.push(event.error)
      if (event.type === 'done') completeJob(mock, event.job)
    }, (index + 2) * SSE_STEP_MS)
  })
}

function intParam(url: URL, name: string, fallback: number): number {
  const raw = url.searchParams.get(name)
  const n = raw === null ? Number.NaN : Number(raw)
  return Number.isInteger(n) && n > 0 ? n : fallback
}

function isUnsafePath(path: string): boolean {
  return path.startsWith('/') || path.split('/').includes('..') || path.includes('\0')
}

const CODESPACE_ROUTES: Schema<'CodespaceRoute'>[] = [
  {
    title: 'Import the underlying repository',
    description: 'Use the GitHub URL and branch that the Codespace was created from.',
    example: 'https://github.com/OWNER/REPO/tree/BRANCH',
  },
  {
    title: 'Run CodeAtlas inside the Codespace',
    description: 'Install CodeAtlas in the Codespace terminal and import the local path.',
    example: 'codeatlas import /workspaces/REPO',
  },
]

// ---------------------------------------------------------------------------------------
// Handlers
// ---------------------------------------------------------------------------------------
export const handlers = [
  // Repos & jobs ---------------------------------------------------------------------------
  http.get(`${API}/repos`, async () => {
    await delay(LATENCY_MS)
    return HttpResponse.json(state.repos)
  }),

  http.post(`${API}/repos`, async ({ request }) => {
    await delay(LATENCY_MS)
    const body = (await request.json()) as Schema<'CreateRepoRequest'>
    if ((body.url == null) === (body.path == null)) {
      return problem(422, "The request is invalid: provide exactly one of 'url' or 'path'", 'validation')
    }
    if (body.url && /github\.dev|codespaces/.test(body.url)) {
      return problem(
        422,
        'Codespace URLs point at a running machine, not a repository, so they cannot be imported.',
        'codespace-url',
        { routes: CODESPACE_ROUTES },
      )
    }
    if (body.url && !body.url.startsWith('https://')) {
      return problem(422, 'Only https:// URLs on an allowlisted host can be imported.', 'url-rejected')
    }
    const source = body.url ?? body.path!
    const existing = state.repos.find((r) => r.source === source.replace(/\.git$/, '') && r.branch === (body.branch ?? null))
    if (existing) {
      return problem(409, `This repository is already imported as '${existing.id}'.`, 'repo-exists', {
        repo_id: existing.id,
      })
    }
    const name = source.replace(/\.git$/, '').split('/').filter(Boolean).pop() ?? 'repo'
    const id = `${name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${(state.nextJobId * 2654435761 >>> 0).toString(16).slice(0, 8).padEnd(8, '0')}`
    const repo: Schema<'RepoSummary'> = {
      id,
      name,
      source_kind: body.url ? 'url' : 'local',
      source: source.replace(/\.git$/, ''),
      branch: body.branch ?? null,
      default_branch: null,
      head_commit: null,
      status: 'indexing',
      error: null,
      created_at: NOW,
      updated_at: NOW,
    }
    const phase = body.url ? 'clone' : 'discover'
    const job = makeJob(state.nextJobId++, id, { phase, progress: { phase, done: 0, total: null } })
    state.repos.push(repo)
    const detail: Schema<'RepoDetail'> = {
      ...structuredClone(repoDetail),
      ...repo,
      local_path: body.path ?? `/home/dev/.local/share/codeatlas/repos/${id}/src`,
      stats: null,
      last_run: null,
      active_job_id: job.id,
      capabilities: {
        ...repoDetail.capabilities, ...(body.path ? localRepoDetail.capabilities : {}),
        semantic_search: false, semantic_reason: 'The repository has not been indexed yet.',
      },
    }
    updateConsent(detail, [])
    state.details.set(id, detail)
    startJob(detail, job)
    return HttpResponse.json({ repo, job } satisfies Schema<'CreateRepoResponse'>, { status: 202 })
  }),

  http.get(`${API}/repos/:repo_id`, async ({ params }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    return detail instanceof Response ? detail : HttpResponse.json(detail)
  }),

  http.delete(`${API}/repos/:repo_id`, async ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (detail.active_job_id != null) return problem(409, 'An indexing job is running for this repository.', 'job-active')
    state.repos = state.repos.filter((r) => r.id !== detail.id)
    state.details.delete(detail.id)
    state.saved.delete(detail.id)
    state.ratings.delete(detail.id)
    state.progress.delete(detail.id)
    return new HttpResponse(null, { status: 204 })
  }),

  http.post(`${API}/repos/:repo_id/refresh`, async ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (detail.active_job_id !== null) {
      return problem(409, 'An indexing job is already running for this repository.', 'job-running')
    }
    const phase = detail.source_kind === 'url' ? 'clone' : 'discover'
    const job = makeJob(state.nextJobId++, detail.id, { kind: 'incremental', phase, progress: { phase, done: 0, total: null } })
    startJob(detail, job)
    return HttpResponse.json({ job } satisfies Schema<'RefreshResponse'>, { status: 202 })
  }),

  http.get(`${API}/jobs/:job_id`, ({ params }) => {
    const job = state.jobs.get(Number(params.job_id))
    return job ? HttpResponse.json(job) : problem(404, `Job ${String(params.job_id)} was not found.`)
  }),

  http.get(`${API}/jobs/:job_id/events`, ({ params }) => {
    const job = state.jobs.get(Number(params.job_id))
    if (!job) return problem(404, `Job ${String(params.job_id)} was not found.`)
    const events: JobEvent[] =
      job.status === 'running' ? jobEventSequence(job.id, job.repo_id, job.kind, state.details.get(job.repo_id)?.source_kind === 'url') : [{ type: 'done', job }]
    const mock = state
    return sse(events, (event) => {
      if (event.type === 'done') completeJob(mock, event.job)
    })
  }),

  // Source & symbols ----------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/tree`, ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    return detail instanceof Response ? detail : HttpResponse.json(buildTree())
  }),

  http.get(`${API}/repos/:repo_id/file`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const path = new URL(request.url).searchParams.get('path') ?? ''
    if (isUnsafePath(path)) return problem(400, 'Path must be repo-relative and stay inside the repository.', 'unsafe-path')
    const file = fileByPath(path)
    return file ? HttpResponse.json(fileContent(file)) : problem(404, `File '${path}' is not indexed.`)
  }),

  http.get(`${API}/repos/:repo_id/definition`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(
      definitionAt(url.searchParams.get('path') ?? '', intParam(url, 'line', 1), Number(url.searchParams.get('col') ?? 0)),
    )
  }),

  http.get(`${API}/repos/:repo_id/references`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const symbol = symbolById(intParam(url, 'symbol_id', 0))
    if (!symbol) return problem(404, 'Symbol not found.')
    const page = intParam(url, 'page', 1)
    const pageSize = intParam(url, 'page_size', 50)
    const items = referencesTo(symbol.id)
    return HttpResponse.json({
      page,
      page_size: pageSize,
      total: items.length,
      symbol: symbolRef(symbol),
      items: items.slice((page - 1) * pageSize, page * pageSize),
    } satisfies Schema<'ReferencePage'>)
  }),

  http.get(`${API}/repos/:repo_id/symbols`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const q = (url.searchParams.get('q') ?? '').toLowerCase()
    const kinds = url.searchParams.getAll('kind')
    const page = intParam(url, 'page', 1)
    const pageSize = intParam(url, 'page_size', 50)
    const matchOf = (name: string): string | null =>
      !q ? null : name === q ? 'exact' : name.startsWith(q) ? 'prefix' : name.includes(q) ? 'substring' : null
    const rank = { exact: 0, prefix: 1, substring: 2 } as Record<string, number>
    const items = SYMBOLS.map((s) => ({ s, m: matchOf(s.name.toLowerCase()) }))
      .filter(({ m }) => !q || m !== null)
      .filter(({ s }) => kinds.length === 0 || kinds.includes(s.kind))
      .sort((a, b) => (rank[a.m ?? ''] ?? 3) - (rank[b.m ?? ''] ?? 3) || b.s.pagerank - a.s.pagerank)
      .map(({ s, m }) => symbolSummary(s, m))
    return HttpResponse.json({
      page,
      page_size: pageSize,
      total: items.length,
      items: items.slice((page - 1) * pageSize, page * pageSize),
    } satisfies Schema<'SymbolPage'>)
  }),

  http.get(`${API}/repos/:repo_id/symbols/:symbol_id`, ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const symbol = symbolById(Number(params.symbol_id))
    return symbol ? HttpResponse.json(symbolDetail(symbol)) : problem(404, 'Symbol not found.')
  }),

  // Graph & impact -------------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/graph`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(
      graphResponse({
        view: (url.searchParams.get('view') ?? 'file') as Schema<'GraphResponse'>['view'],
        focus: url.searchParams.get('focus'),
        depth: intParam(url, 'depth', 1),
        minConfidence: (url.searchParams.get('min_confidence') ?? 'inferred') as Schema<'Confidence'>,
        maxNodes: intParam(url, 'max_nodes', 300),
        direction: url.searchParams.get('direction') ?? 'both',
        nodeTypes: url.searchParams.getAll('node_types'),
        edgeTypes: url.searchParams.getAll('edge_types'),
        groupDepth: intParam(url, 'group_depth', state.settings.architecture.group_depth),
      }),
    )
  }),

  http.get(`${API}/repos/:repo_id/callpaths`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(callPaths(url.searchParams.get('from') ?? '', url.searchParams.get('to') ?? '', intParam(url, 'max_depth', 6), (url.searchParams.get('min_confidence') ?? 'inferred') as Schema<'Confidence'>))
  }),

  http.get(`${API}/repos/:repo_id/callgraph`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(callGraph(url.searchParams.get('entry') ?? 'symbol:1', intParam(url, 'depth', 3), (url.searchParams.get('min_confidence') ?? 'inferred') as Schema<'Confidence'>, intParam(url, 'max_nodes', 300)))
  }),

  http.get(`${API}/repos/:repo_id/metrics`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    return HttpResponse.json(metricsResponse(intParam(new URL(request.url), 'limit', 25)))
  }),

  http.get(`${API}/repos/:repo_id/impact`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(impactResponse(
      url.searchParams.get('target') ?? 'file:4', intParam(url, 'depth', 5),
      url.searchParams.getAll('edge_types') as Schema<'EdgeType'>[],
      (url.searchParams.get('min_confidence') ?? 'inferred') as Schema<'Confidence'>,
      intParam(url, 'max_nodes', 300),
    ))
  }),

  // Search ---------------------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/search`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const q = url.searchParams.get('q') ?? ''
    if (!q) return problem(422, 'The request is invalid: query.q: Field required', 'validation')
    const mode = (url.searchParams.get('mode') ?? state.settings.search.default_mode) as Schema<'SearchMode'>
    return HttpResponse.json(searchResults(q, mode, intParam(url, 'page', 1), intParam(url, 'page_size', 20), url.searchParams.getAll('lang'), url.searchParams.get('path')))
  }),

  // AI -------------------------------------------------------------------------------------
  http.post(`${API}/repos/:repo_id/ask`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (!hasConsent(detail.id) && state.settings.ai.provider) {
      return problem(403, 'Grant AI consent for the active provider in repository Settings.', 'ai-consent-required')
    }
    const body = (await request.json()) as Schema<'AskRequest'>
    const provider = state.settings.ai.provider
    if (!provider) return problem(503, 'Choose an AI provider in Settings.', 'ai-provider-required')
    if (!body.question?.trim() || body.question.length > 4000) return problem(422, 'Question must contain between 1 and 4,000 characters.', 'validation')
    const events = askEvents(body.question, provider, state.settings.ai.models[provider].answer)
    const final = events.find((event) => event.type === 'final')
    if (final) {
      final.save_proof = crypto.randomUUID()
      state.issuedAnswers.set(final.save_proof, JSON.stringify([detail.id, body.question, final.answer]))
    }
    return sse(events)
  }),

  http.post(`${API}/repos/:repo_id/consent`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'ConsentRequest'>
    if (body.granted && !body.provider) return problem(422, 'Provider is required when granting consent.', 'validation')
    if (body.embeddings) {
      if (body.provider !== 'gemini' || (body.granted && !body.model)) return problem(422, 'Gemini model is required.', 'validation')
      if (body.granted && (!state.settings.ai.provider || state.settings.embeddings.provider !== 'gemini' || body.model !== state.settings.embeddings.model)) return problem(409, 'Select this Gemini embedding model in Settings first.', 'embedding-settings')
      detail.ai_consent_status.embedding_model_grant = body.granted ? body.model ?? null : null
      return HttpResponse.json({ ...consentResponse(body, detail.ai_consent_status), ai_consent: body.granted, repo_id: detail.id })
    }
    if (!body.granted && !body.provider) detail.ai_consent_status.embedding_model_grant = null
    const others = detail.ai_consent_status.grants.filter((g) => body.provider && g.provider !== body.provider)
    updateConsent(detail, body.granted && body.provider
      ? [...others, { provider: body.provider, model: body.model ?? null, granted_at: NOW }]
      : others)
    return HttpResponse.json({ ...consentResponse(body, detail.ai_consent_status), repo_id: detail.id })
  }),

  http.post(`${API}/repos/:repo_id/explain`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'ExplainRequest'>
    const status = aiStatus(detail, true)
    if (status !== 'ready') {
      return HttpResponse.json({
        ...explainResponse(body),
        ai_status: status,
        answer: null,
      } satisfies Schema<'ExplainResponse'>)
    }
    return HttpResponse.json(explainResponse(body))
  }),

  http.post(`${API}/repos/:repo_id/saved-answers`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'SaveAnswerRequest'>
    if (!body.question?.trim() || !Array.isArray(body.answer?.claims)) {
      return problem(422, 'Provide a question and an answer.', 'validation')
    }
    const items = state.saved.get(detail.id) ?? []
    const verified = body.save_proof && state.issuedAnswers.get(body.save_proof) ===
      JSON.stringify([detail.id, body.question, body.answer])
    const missing = 'The indexed source does not establish this. The server could not verify the provenance of this submitted answer.'
    const answer: Schema<'GroundedAnswer'> = verified ? body.answer : {
      ...body.answer,
      claims: body.answer.claims.map((claim) => ({
        ...claim, citations: [], validation: 'unverified', validation_notes: [missing],
      })),
      citations: [], searched: [], cached: false, insufficient_evidence: true, missing,
      validation: {
        claims: body.answer.claims.length, supported: 0, weakly_supported: 0,
        unsupported: 0, unverified: body.answer.claims.length, general: 0, removed_citation_ids: [],
      },
    }
    const saved: Schema<'SavedAnswer'> = {
      id: Math.max(0, ...items.map((s) => s.id)) + 1,
      question: body.question,
      answer,
      created_at: NOW,
    }
    state.saved.set(detail.id, [...items, saved])
    return HttpResponse.json(saved, { status: 201 })
  }),

  http.get(`${API}/repos/:repo_id/saved-answers`, ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    return HttpResponse.json({ items: state.saved.get(detail.id) ?? [] } satisfies Schema<'SavedAnswerList'>)
  }),

  http.delete(`${API}/repos/:repo_id/saved-answers/:answer_id`, ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const previous = state.saved.get(detail.id) ?? []
    const remaining = previous.filter((item) => item.id !== Number(params.answer_id))
    state.saved.set(detail.id, remaining)
    return remaining.length < previous.length
      ? new HttpResponse(null, { status: 204 })
      : problem(404, 'Saved answer not found.')
  }),

  // Overview, architecture, git ------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/overview`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const ai = new URL(request.url).searchParams.get('ai') === 'true'
    const status = aiStatus(detail, ai)
    return HttpResponse.json({ ...overviewResponse(status === 'ready', state.settings.architecture.group_depth), repo_id: detail.id, ai_status: status })
  }),

  http.get(`${API}/repos/:repo_id/architecture`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const ai = url.searchParams.get('ai') === 'true'
    const status = aiStatus(detail, ai)
    const body = architectureResponse(status === 'ready', intParam(url, 'group_depth', state.settings.architecture.group_depth))
    return HttpResponse.json({ ...body, repo_id: detail.id, ai_status: status })
  }),

  ...(
    [
      ['hotspots', (url: URL) => ({ ...hotspots, items: hotspots.items.slice(0, intParam(url, 'limit', 30)) })],
      ['history', (url: URL) => gitHistory(url.searchParams.get('path'), intParam(url, 'page', 1), intParam(url, 'page_size', 50))],
      ['cochange', (url: URL) => cochange(url.searchParams.get('path'), intParam(url, 'limit', 20))],
      ['activity', (url: URL) => activity(url.searchParams.has('weeks') ? intParam(url, 'weeks', 20) : null)],
    ] as const
  ).map(([name, build]) =>
    http.get(`${API}/repos/:repo_id/git/${name}`, ({ params, request }) => {
      const detail = repoOr404(params.repo_id as string)
      if (detail instanceof Response) return detail
      if (!detail.capabilities.git) {
        return problem(409, detail.capabilities.git_reason ?? 'Not a git repository.', 'not-a-git-repository')
      }
      const url = new URL(request.url)
      const path = url.searchParams.get('path')
      if (path !== null && isUnsafePath(path)) return problem(400, 'The path is not a valid repository-relative path.', 'invalid-path')
      if (path !== null && !fileByPath(path)) return problem(404, 'No indexed file or commit has that path.', 'path-not-found')
      return HttpResponse.json(build(url))
    }),
  ),

  // Learning & interview -------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/learning`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const level = (url.searchParams.get('level') ?? 'beginner') as Schema<'Level'>
    const wantsAi = url.searchParams.get('ai') === 'true'
    const status = aiStatus(detail, wantsAi)
    const result = learningResponse(level, status === 'ready')
    const progress = state.progress.get(detail.id)
    const stages = result.stages.map((stage) => ({ ...stage, status: progress?.get(stage.id)?.status ?? stage.status }))
    const completed = stages.filter((stage) => stage.status === 'completed').length +
      [...(progress?.values() ?? [])].filter((entry) => entry.kind !== 'stage' && (entry.status === 'correct' || entry.status === 'completed')).length
    const itemProgress: Schema<'LearningResponse'>['item_progress'] = {}
    for (const entry of progress?.values() ?? []) {
      if (entry.kind === 'quiz' || entry.kind === 'exercise') {
        itemProgress[entry.item_id] = { kind: entry.kind, status: entry.status, score: entry.score, updated_at: entry.updated_at }
      }
    }
    return HttpResponse.json({ ...result, repo_id: detail.id, stages, completed_items: completed, item_progress: itemProgress, ai_status: status })
  }),

  http.post(`${API}/repos/:repo_id/learning/progress`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const result = progressResponse((await request.json()) as Schema<'ProgressRequest'>)
    const progress = state.progress.get(detail.id) ?? new Map<string, Schema<'ProgressResponse'>>()
    progress.set(result.item_id, result)
    state.progress.set(detail.id, progress)
    return HttpResponse.json(result)
  }),

  http.get(`${API}/repos/:repo_id/interview`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const category = url.searchParams.get('category') as Schema<'InterviewCategory'> | null
    const wantsAi = url.searchParams.get('ai') === 'true'
    const status = aiStatus(detail, wantsAi)
    const body = interviewResponse(category, status === 'ready', state.ratings.get(detail.id))
    return HttpResponse.json({ ...body, repo_id: detail.id, ai_status: status })
  }),

  http.post(`${API}/repos/:repo_id/interview/rating`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'RatingRequest'>
    const ratings = state.ratings.get(detail.id) ?? new Map<string, number>()
    ratings.set(body.question_id, body.rating)
    state.ratings.set(detail.id, ratings)
    return HttpResponse.json({ ...body, updated_at: NOW } satisfies Schema<'RatingResponse'>)
  }),

  http.post(`${API}/repos/:repo_id/interview/grade`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (!hasConsent(detail.id) && state.settings.ai.provider) {
      return problem(403, 'Grant AI consent for the active provider in repository Settings.', 'ai-consent-required')
    }
    if (!state.settings.ai.provider) return problem(503, 'Choose an AI provider in Settings.', 'ai-provider-required')
    return HttpResponse.json(gradeResponse((await request.json()) as Schema<'GradeRequest'>))
  }),

  // Export ---------------------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/export`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const kind = url.searchParams.get('kind') as ExportEnvelope['kind'] | null
    const format = url.searchParams.get('format') ?? 'md'
    if (!kind || !['overview', 'architecture', 'dependencies', 'learning', 'interview', 'saved_answers', 'normalized'].includes(kind) ||
      !['md', 'json'].includes(format) || (kind === 'normalized' && format === 'md')) {
      return problem(422, 'Choose a supported export kind and format.', 'validation')
    }
    const filename = `${detail.id}-${kind}.${format}`
    const headers = { 'Content-Disposition': `attachment; filename="${filename}"` }
    const body = exportJson(kind, detail, state.saved.get(detail.id) ?? [], state.ratings.get(detail.id))
    return format === 'json'
      ? HttpResponse.json(body, { headers })
      : HttpResponse.text(exportMarkdown(body), { headers: { ...headers, 'Content-Type': 'text/markdown' } })
  }),

  // Settings & meta ------------------------------------------------------------------------
  http.get(`${API}/settings`, () => HttpResponse.json(state.settings)),

  http.put(`${API}/settings`, async ({ request }) => {
    state.settings = applySettingsUpdate(state.settings, (await request.json()) as Schema<'SettingsUpdate'>)
    for (const detail of state.details.values()) updateConsent(detail)
    return HttpResponse.json(state.settings)
  }),

  http.get(`${API}/providers`, () => HttpResponse.json({
    ...providers,
    active_provider: state.settings.ai.provider,
    providers: providers.providers.map((provider) => {
      const { answer, fast } = state.settings.ai.models[provider.name]
      const { context_token_budget: general, context_token_budgets: own } = state.settings.ai
      const offered = provider.available_models
      const selected = [answer, fast].filter((id) => !offered.some((model) => model.id === id))
        .map((id) => ({ id, free_tier: false, available: provider.models_source === 'live' ? false : null, context_token_budget: general }))
      return {
        ...provider, default_model: answer, models: [...new Set([answer, fast])],
        available_models: [...offered, ...selected].map((model) => ({
          ...model, context_token_budget: own[`${provider.name}/${model.id}`] || own[provider.name] || general,
        })),
      }
    }),
  })),
  http.get(`${API}/languages`, () => HttpResponse.json(languages)),
  http.get(`${API}/usage`, ({ request }) => HttpResponse.json(usage(new URL(request.url).searchParams.get('repo_id')))),
]
