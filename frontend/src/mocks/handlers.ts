/**
 * MSW request handlers: one per OpenAPI operation, answering from the fixture repository.
 * `handlers.test.ts` fails if an operation in openapi.json has no handler here.
 */
import { HttpResponse, delay, http } from 'msw'

import type { ExportEnvelope, JobEvent, Schema } from '@/api/types'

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

// ---------------------------------------------------------------------------------------
// Mutable mock state (reset between tests)
// ---------------------------------------------------------------------------------------
interface MockState {
  repos: Schema<'RepoSummary'>[]
  details: Map<string, Schema<'RepoDetail'>>
  jobs: Map<number, Schema<'Job'>>
  nextJobId: number
  settings: Schema<'Settings'>
  saved: Schema<'SavedAnswer'>[]
  ratings: Map<string, number>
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
    saved: structuredClone(savedAnswers),
    ratings: new Map(),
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

function sse(events: unknown[]): HttpResponse<ReadableStream> {
  const encoder = new TextEncoder()
  const stream = new ReadableStream({
    async start(controller) {
      for (const event of events) {
        if (SSE_STEP_MS) await delay(SSE_STEP_MS)
        const type = (event as { type: string }).type
        controller.enqueue(encoder.encode(`event: ${type}\ndata: ${JSON.stringify(event)}\n\n`))
      }
      controller.close()
    },
  })
  return new HttpResponse(stream, {
    headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' },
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
    const existing = state.repos.find((r) => r.source === source.replace(/\.git$/, ''))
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
    const job = makeJob(state.nextJobId++, id, { phase: body.url ? 'clone' : 'discover' })
    state.repos.push(repo)
    state.jobs.set(job.id, job)
    state.details.set(id, {
      ...structuredClone(repoDetail),
      ...repo,
      local_path: body.path ?? `/home/dev/.local/share/codeatlas/repos/${id}/src`,
      stats: null,
      last_run: null,
      active_job_id: job.id,
    })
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
    state.repos = state.repos.filter((r) => r.id !== detail.id)
    state.details.delete(detail.id)
    return new HttpResponse(null, { status: 204 })
  }),

  http.post(`${API}/repos/:repo_id/refresh`, async ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (detail.active_job_id !== null) {
      return problem(409, 'An indexing job is already running for this repository.', 'job-running')
    }
    const job = makeJob(state.nextJobId++, detail.id, { kind: 'incremental', phase: 'discover' })
    state.jobs.set(job.id, job)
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
      job.status === 'running' ? jobEventSequence(job.id, job.repo_id) : [{ type: 'done', job }]
    return sse(events)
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
      }),
    )
  }),

  http.get(`${API}/repos/:repo_id/callpaths`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(callPaths(url.searchParams.get('from') ?? '', url.searchParams.get('to') ?? ''))
  }),

  http.get(`${API}/repos/:repo_id/callgraph`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    return HttpResponse.json(callGraph(url.searchParams.get('entry') ?? 'symbol:1', intParam(url, 'depth', 3)))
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
    return HttpResponse.json(impactResponse(url.searchParams.get('target') ?? 'file:4', intParam(url, 'depth', 5)))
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
    return HttpResponse.json(searchResults(q, mode, intParam(url, 'page', 1), intParam(url, 'page_size', 20)))
  }),

  // AI -------------------------------------------------------------------------------------
  http.post(`${API}/repos/:repo_id/ask`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (!detail.ai_consent) {
      return problem(403, 'AI consent has not been granted for this repository.', 'ai-consent-required')
    }
    const body = (await request.json()) as Schema<'AskRequest'>
    return sse(askEvents(body.question))
  }),

  http.post(`${API}/repos/:repo_id/consent`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'ConsentRequest'>
    detail.ai_consent = body.granted
    return HttpResponse.json({ ...consentResponse(body), repo_id: detail.id })
  }),

  http.post(`${API}/repos/:repo_id/explain`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'ExplainRequest'>
    if (!detail.ai_consent) {
      return HttpResponse.json({
        ...explainResponse(body),
        ai_status: 'no_consent',
        answer: null,
      } satisfies Schema<'ExplainResponse'>)
    }
    return HttpResponse.json(explainResponse(body))
  }),

  http.post(`${API}/repos/:repo_id/saved-answers`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'SaveAnswerRequest'>
    const saved: Schema<'SavedAnswer'> = {
      id: Math.max(0, ...state.saved.map((s) => s.id)) + 1,
      question: body.question,
      answer: body.answer,
      created_at: NOW,
    }
    state.saved.push(saved)
    return HttpResponse.json(saved, { status: 201 })
  }),

  http.get(`${API}/repos/:repo_id/saved-answers`, ({ params }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    return HttpResponse.json({ items: state.saved } satisfies Schema<'SavedAnswerList'>)
  }),

  http.delete(`${API}/repos/:repo_id/saved-answers/:answer_id`, ({ params }) => {
    const before = state.saved.length
    state.saved = state.saved.filter((s) => s.id !== Number(params.answer_id))
    return state.saved.length < before
      ? new HttpResponse(null, { status: 204 })
      : problem(404, 'Saved answer not found.')
  }),

  // Overview, architecture, git ------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/overview`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const ai = new URL(request.url).searchParams.get('ai') === 'true'
    const body = overviewResponse(ai && detail.ai_consent)
    if (ai && !detail.ai_consent) body.ai_status = 'no_consent'
    return HttpResponse.json(body)
  }),

  http.get(`${API}/repos/:repo_id/architecture`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const ai = new URL(request.url).searchParams.get('ai') === 'true'
    const body = architectureResponse(ai && detail.ai_consent)
    if (ai && !detail.ai_consent) body.ai_status = 'no_consent'
    return HttpResponse.json(body)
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
      return HttpResponse.json(build(new URL(request.url)))
    }),
  ),

  // Learning & interview -------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/learning`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const level = (new URL(request.url).searchParams.get('level') ?? 'beginner') as Schema<'Level'>
    return HttpResponse.json(learningResponse(level))
  }),

  http.post(`${API}/repos/:repo_id/learning/progress`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    return HttpResponse.json(progressResponse((await request.json()) as Schema<'ProgressRequest'>))
  }),

  http.get(`${API}/repos/:repo_id/interview`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const category = url.searchParams.get('category') as Schema<'InterviewCategory'> | null
    const body = interviewResponse(category, url.searchParams.get('ai') === 'true' && detail.ai_consent)
    body.questions = body.questions.map((q) => ({ ...q, last_rating: state.ratings.get(q.id) ?? q.last_rating }))
    return HttpResponse.json(body)
  }),

  http.post(`${API}/repos/:repo_id/interview/rating`, async ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const body = (await request.json()) as Schema<'RatingRequest'>
    state.ratings.set(body.question_id, body.rating)
    return HttpResponse.json({ ...body, updated_at: NOW } satisfies Schema<'RatingResponse'>)
  }),

  http.post(`${API}/repos/:repo_id/interview/grade`, async ({ params, request }) => {
    await delay(LATENCY_MS)
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    if (!detail.ai_consent) {
      return problem(403, 'AI consent has not been granted for this repository.', 'ai-consent-required')
    }
    return HttpResponse.json(gradeResponse((await request.json()) as Schema<'GradeRequest'>))
  }),

  // Export ---------------------------------------------------------------------------------
  http.get(`${API}/repos/:repo_id/export`, ({ params, request }) => {
    const detail = repoOr404(params.repo_id as string)
    if (detail instanceof Response) return detail
    const url = new URL(request.url)
    const kind = (url.searchParams.get('kind') ?? 'overview') as ExportEnvelope['kind']
    const format = url.searchParams.get('format') ?? 'md'
    const filename = `${detail.name}-${kind}.${format}`
    const headers = { 'Content-Disposition': `attachment; filename="${filename}"` }
    return format === 'json'
      ? HttpResponse.json(exportJson(kind), { headers })
      : HttpResponse.text(exportMarkdown(kind), { headers: { ...headers, 'Content-Type': 'text/markdown' } })
  }),

  // Settings & meta ------------------------------------------------------------------------
  http.get(`${API}/settings`, () => HttpResponse.json(state.settings)),

  http.put(`${API}/settings`, async ({ request }) => {
    state.settings = applySettingsUpdate(state.settings, (await request.json()) as Schema<'SettingsUpdate'>)
    return HttpResponse.json(state.settings)
  }),

  http.get(`${API}/providers`, () => HttpResponse.json(providers)),
  http.get(`${API}/languages`, () => HttpResponse.json(languages)),
  http.get(`${API}/usage`, ({ request }) => HttpResponse.json(usage(new URL(request.url).searchParams.get('repo_id')))),
]
