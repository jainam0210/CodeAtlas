/**
 * Contract coverage for the mock layer:
 * - every operation in openapi.json has an MSW handler (and no handler is orphaned);
 * - every handler answers its operation with a documented status and media type.
 */
import { describe, expect, it } from 'vitest'

import openapi from '@/api/openapi.json'
import { parseSse } from '@/api/sse'
import type { AskEvent, JobEvent, Schema } from '@/api/types'
import { handlers } from '@/mocks/handlers'
import { groundedAnswer } from '@/mocks/fixtures/ai'

const ORIGIN = 'http://127.0.0.1:8765'
const REPO = 'taskboard-3f9a1c2e'

type Operation = {
  operationId: string
  parameters?: { name: string; in: string; required?: boolean }[]
  requestBody?: unknown
  responses: Record<string, { content?: Record<string, unknown> }>
}

const operations = Object.entries(openapi.paths as Record<string, Record<string, Operation>>).flatMap(
  ([path, item]) => Object.entries(item).map(([method, op]) => ({ method: method.toUpperCase(), path, op })),
)

const toMsw = (path: string) => `*${path.replace(/\{(\w+)\}/g, ':$1')}`

const handlerKeys = new Set(
  handlers.map((h) => {
    const info = h.info as { method: string; path: string }
    return `${info.method} ${info.path}`
  }),
)

/** Valid example values for required query parameters and bodies, keyed by operationId. */
const QUERY: Record<string, Record<string, string>> = {
  get_file: { path: 'backend/taskboard/api/routes.py' },
  get_definition: { path: 'backend/taskboard/api/routes.py', line: '22', col: '18' },
  get_references: { symbol_id: '8' },
  get_callpaths: { from: 'symbol:3', to: 'symbol:10' },
  get_callgraph: { entry: 'symbol:2' },
  get_impact: { target: 'file:4' },
  search: { q: 'task' },
  export: { kind: 'overview', format: 'json' },
}

const BODY: Record<string, unknown> = {
  create_repo: { url: 'https://github.com/example-org/inventory' },
  ask: { question: 'What happens when a task is created?' },
  set_consent: { granted: true, provider: 'gemini' },
  explain: { symbol_id: 8, level: 'beginner' },
  create_saved_answer: { question: 'Q?', answer: groundedAnswer },
  post_learning_progress: { item_id: 'quiz:execution_paths:1', kind: 'quiz', answer: ['b'] },
  post_interview_rating: { question_id: 'architecture:1', rating: 4 },
  post_interview_grade: { question_id: 'architecture:1', answer_text: 'It calls the service.' },
  put_settings: { search: { default_mode: 'hybrid' } },
}

function buildUrl(path: string, op: Operation): string {
  const concrete = path
    .replace('{repo_id}', REPO)
    .replace('{job_id}', '7')
    .replace('{symbol_id}', '8')
    .replace('{answer_id}', '1')
  const query = new URLSearchParams(QUERY[op.operationId] ?? {})
  return `${ORIGIN}${concrete}${query.size ? `?${query}` : ''}`
}

async function selectProvider() {
  await fetch(`${ORIGIN}/api/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ai: { provider: 'gemini' } }),
  })
}

async function grantConsent() {
  await selectProvider()
  await fetch(`${ORIGIN}/api/repos/${REPO}/consent`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ granted: true, provider: 'gemini' }),
  })
}

describe('MSW handlers', () => {
  it('cover every OpenAPI operation exactly', () => {
    const expected = new Set(operations.map(({ method, path }) => `${method} ${toMsw(path)}`))
    expect([...expected].filter((k) => !handlerKeys.has(k))).toEqual([])
    expect([...handlerKeys].filter((k) => !expected.has(k))).toEqual([])
  })

  it.each(operations.map((o) => [o.op.operationId, o] as const))(
    '%s answers with a documented status and media type',
    async (_id, { method, path, op }) => {
      if (['ask', 'post_interview_grade'].includes(op.operationId)) await grantConsent()
      const body = BODY[op.operationId]
      const res = await fetch(buildUrl(path, op), {
        method,
        headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      })
      expect(Object.keys(op.responses)).toContain(String(res.status))
      expect(res.status).toBeLessThan(300)
      const contentType = res.headers.get('content-type') ?? ''
      const mediaTypes = Object.keys(op.responses[String(res.status)]?.content ?? {})
      // 204 responses document no content and send none.
      const matches =
        res.status === 204
          ? mediaTypes.length === 0 && (await res.text()) === ''
          : mediaTypes.some((m) => contentType.startsWith(m))
      expect(matches).toBe(true)
      const parsed = contentType.startsWith('application/json') ? await res.json() : {}
      expect(parsed).toBeTypeOf('object')
    },
  )
})

describe('mock behaviour', () => {
  it('uses the same grouping for architecture facts and subsystem or layer focus', async () => {
    const repo = `${ORIGIN}/api/repos/${REPO}`
    const graph = `${repo}/graph?view=architecture&group_depth=1`
    const coarse = (await (await fetch(graph)).json()) as { nodes: { id: string; kind: string }[] }
    const facts = (await (await fetch(`${repo}/architecture?group_depth=1`)).json()) as { subsystems: { id: string; layer: string }[] }
    const systems = coarse.nodes.filter((n) => n.kind === 'subsystem').map((n) => n.id)
    expect(systems).toEqual(facts.subsystems.map((system) => system.id))
    const backend = facts.subsystems.find((system) => system.id === 'subsystem:backend')!
    expect(backend).toBeDefined()
    for (const focus of [backend.id, `layer:${backend.layer}`]) {
      const focused = await fetch(`${graph}&focus=${focus}&depth=1`)
      expect(await focused.json()).toMatchObject({ focus, nodes: expect.arrayContaining([expect.objectContaining({ id: backend.id })]) })
    }
  })

  it('streams a complete job event sequence ending in done', async () => {
    const created = await fetch(`${ORIGIN}/api/repos`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: 'https://github.com/example-org/inventory' }),
    })
    expect(created.status).toBe(202)
    const { job } = (await created.json()) as { job: { id: number } }
    const res = await fetch(`${ORIGIN}/api/jobs/${job.id}/events`)
    const events: JobEvent[] = []
    for await (const e of parseSse<JobEvent>(res.body!)) events.push(e)
    expect(events[0]?.type).toBe('phase')
    expect(events.at(-1)?.type).toBe('done')
    expect(events.some((e) => e.type === 'file_error')).toBe(true)
  })

  it('requires consent before ask, then streams context, deltas and a final answer', async () => {
    const url = `${ORIGIN}/api/repos/${REPO}/ask`
    const init = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: 'What happens when a task is created?' }),
    }
    expect((await fetch(url, init)).status).toBe(503)
    await selectProvider()
    expect((await fetch(url, init)).status).toBe(403)
    await grantConsent()
    const events: AskEvent[] = []
    for await (const e of parseSse<AskEvent>((await fetch(url, init)).body!)) events.push(e)
    expect(events[0]?.type).toBe('context')
    expect(events.filter((e) => e.type === 'delta').length).toBeGreaterThan(1)
    const final = events.at(-1)
    expect(final?.type).toBe('final')
    const answer = final?.type === 'final' ? final.answer : null
    expect(answer?.citations.length).toBeGreaterThan(0)
    expect(answer?.claims.some((c) => c.validation === 'weakly_supported')).toBe(true)
    if (final?.type !== 'final') throw new Error('Expected a final answer')
    const save = async (question: string) => {
      const response = await fetch(`${ORIGIN}/api/repos/${REPO}/saved-answers`, {
        ...init, body: JSON.stringify({ question, answer, save_proof: final.save_proof }),
      })
      expect(response.status).toBe(201)
      return await response.json() as Schema<'SavedAnswer'>
    }
    expect((await save('What happens when a task is created?')).answer.citations).toEqual(answer?.citations)
    const changed = await save('A different question.')
    expect(changed.answer.citations).toEqual([])
    expect(changed.answer.claims.every((claim) => claim.validation === 'unverified')).toBe(true)

  })

  it('scopes consent to the active provider', async () => {
    const send = (path: string, method: string, body: unknown) =>
      fetch(`${ORIGIN}/api${path}`, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const detail = async () => (await (await fetch(`${ORIGIN}/api/repos/${REPO}`)).json()) as Schema<'RepoDetail'>
    await send('/settings', 'PUT', { ai: { provider: 'gemini' } })
    await send(`/repos/${REPO}/consent`, 'POST', { granted: true, provider: 'gemini' })
    expect((await detail()).ai_consent_status).toMatchObject({ granted: true, needs_reconsent: false })
    await send('/settings', 'PUT', { ai: { provider: 'groq' } })
    const switched = await detail()
    expect(switched.ai_consent).toBe(false)
    expect(switched.ai_consent_status).toMatchObject({ active_provider: 'groq', granted: false, needs_reconsent: true })
    await send('/settings', 'PUT', { ai: { provider: 'gemini' } })
    expect((await detail()).ai_consent).toBe(true)
  })

  it('rejects Codespace URLs with the supported routes', async () => {
    const res = await fetch(`${ORIGIN}/api/repos`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: 'https://fluffy-space-xyz.github.dev/' }),
    })
    expect(res.status).toBe(422)
    const problem = (await res.json()) as { routes: unknown[] }
    expect(problem.routes).toHaveLength(2)
  })

  it('rejects traversal in file paths', async () => {
    const res = await fetch(`${ORIGIN}/api/repos/${REPO}/file?path=../../etc/passwd`)
    expect(res.status).toBe(400)
    expect(res.headers.get('content-type')).toContain('application/problem+json')
  })

  it('hides git features for non-git repositories', async () => {
    const res = await fetch(`${ORIGIN}/api/repos/notes-cli-7b20d4aa/git/hotspots`)
    expect(res.status).toBe(409)
  })

  it('checks quiz answers against the expected option', async () => {
    const post = (answer: string[]) =>
      fetch(`${ORIGIN}/api/repos/${REPO}/learning/progress`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_id: 'quiz:execution_paths:1', kind: 'quiz', answer }),
      }).then((r) => r.json() as Promise<{ correct: boolean }>)
    expect((await post(['b'])).correct).toBe(true)
    expect((await post(['a'])).correct).toBe(false)
  })

  it('returns recorded quiz and exercise progress keyed by item id', async () => {
    await fetch(`${ORIGIN}/api/repos/${REPO}/learning/progress`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id: 'exercise:entry_points:locate', kind: 'exercise', answer: ['symbol:1'] }),
    })
    const learning = (await fetch(`${ORIGIN}/api/repos/${REPO}/learning`).then((r) => r.json())) as {
      item_progress: Record<string, { kind: string; status: string; score: number | null }>
    }
    expect(learning.item_progress['exercise:entry_points:locate']).toMatchObject({ kind: 'exercise', status: 'correct', score: 1 })
    expect(Object.values(learning.item_progress).every((entry) => entry.kind === 'quiz' || entry.kind === 'exercise')).toBe(true)
  })

  it('gives file tree entries the file id used by graph and impact targets', async () => {
    type Tree = { kind: string; path: string; file_id: number | null; children: Tree[] | null }
    const tree = (await fetch(`${ORIGIN}/api/repos/${REPO}/tree`).then((r) => r.json())) as Tree
    const files = (node: Tree): Tree[] => node.kind === 'dir' ? (node.children ?? []).flatMap(files) : [node]
    const models = files(tree).find((node) => node.path === 'backend/taskboard/db/models.py')
    expect(models?.file_id).toBe(4)
    expect(tree.file_id).toBeNull()
    const impact = (await fetch(`${ORIGIN}/api/repos/${REPO}/impact?target=file:${models?.file_id}`).then((r) => r.json())) as { target: { path: string } }
    expect(impact.target.path).toBe('backend/taskboard/db/models.py')
  })

  it('returns 404 problems for unknown repositories', async () => {
    const res = await fetch(`${ORIGIN}/api/repos/missing-00000000`)
    expect(res.status).toBe(404)
  })
})
