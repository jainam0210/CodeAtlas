import type { AskEvent, Schema } from '@/api/types'

import { NOW, REPO_ID, SYMBOLS, citation, symbolRef } from './base'

const C1 = citation('C1', 'backend/taskboard/api/routes.py', 18, 23, 'taskboard.api.routes.create_task')
const C2 = citation(
  'C2',
  'backend/taskboard/services/tasks.py',
  26,
  34,
  'taskboard.services.tasks.TaskService.create_task',
)
const C3 = citation('C3', 'backend/taskboard/db/models.py', 13, 22, 'taskboard.db.models.Task')

export const groundedAnswer: Schema<'GroundedAnswer'> = {
  answer_markdown:
    'A `POST /api/tasks` request is handled by `create_task` in `routes.py` [C1], which ' +
    'builds a `TaskService` and calls `TaskService.create_task` [C2]. That method strips the ' +
    'title, rejects empty titles with `ValueError`, and persists a `Task` row through the ' +
    'SQLAlchemy session [C2][C3].\n\nThe 201 status code is declared on the route decorator ' +
    '[C1]. Input validation beyond the empty-title check is not visible in the indexed source.',
  claims: [
    {
      text: '`create_task` in routes.py handles POST /api/tasks.',
      kind: 'repository',
      citations: [C1],
      validation: 'supported',
      validation_notes: [],
    },
    {
      text: '`TaskService.create_task` rejects empty titles with `ValueError`.',
      kind: 'repository',
      citations: [C2],
      validation: 'supported',
      validation_notes: [],
    },
    {
      text: 'Tasks are persisted through an SQLAlchemy `Session`.',
      kind: 'repository',
      citations: [C2, C3],
      validation: 'weakly_supported',
      validation_notes: ['`Session` does not appear in the cited excerpts.'],
    },
    {
      text: 'FastAPI validates request bodies against declared parameter types.',
      kind: 'general',
      citations: [],
      validation: 'general',
      validation_notes: [],
    },
  ],
  insufficient_evidence: false,
  missing: 'Validation rules beyond the empty-title check.',
  followups: [
    'Where is the database session created?',
    'Which tests cover task creation?',
  ],
  searched: [
    'hybrid_graph: "what happens when a task is created" (12 chunks)',
    'symbol: create_task (2 matches)',
    'graph neighbours of taskboard.api.routes.create_task',
  ],
  citations: [C1, C2, C3],
  provider: 'gemini',
  model: 'gemini-2.5-flash',
  cached: false,
  validation: {
    claims: 4,
    supported: 2,
    weakly_supported: 1,
    unsupported: 0,
    unverified: 0,
    general: 1,
    removed_citation_ids: [],
  },
}

export const insufficientAnswer: Schema<'GroundedAnswer'> = {
  answer_markdown: 'The indexed source does not establish this.',
  claims: [],
  insufficient_evidence: true,
  missing: 'No code mentions rate limiting, throttling or request quotas.',
  followups: ['Which middleware does the app install?'],
  searched: ['hybrid_graph: "how is rate limiting configured" (12 chunks)'],
  citations: [],
  provider: 'gemini',
  model: 'gemini-2.5-flash',
  cached: false,
  validation: {
    claims: 0,
    supported: 0,
    weakly_supported: 0,
    unsupported: 0,
    unverified: 0,
    general: 0,
    removed_citation_ids: [],
  },
}

function tokensOf(c: Schema<'Citation'>): number {
  return (c.end_line - c.start_line + 1) * 11
}

/** Streamed sequence for POST /ask. Questions mentioning "rate limit" get no evidence. */
export function askEvents(question: string, provider: Schema<'ProviderName'>, model: string): AskEvent[] {
  const answer = { ...(/rate.?limit/i.test(question) ? insufficientAnswer : groundedAnswer), provider, model }
  const context: AskEvent = {
    type: 'context',
    question_kind: 'symbol',
    items: answer.citations.map((c, i) => ({
      citation: c,
      reason: i === 0 ? 'search hit + named symbol' : 'graph neighbour (calls)',
      tokens: tokensOf(c),
    })),
    graph_summary: 'create_task → TaskService.create_task → Task (2 inferred, 1 confirmed edges)',
    provider: answer.provider,
    model: answer.model,
  }
  const words = answer.answer_markdown.split(/(?<=\s)/)
  const deltas: AskEvent[] = []
  for (let i = 0; i < words.length; i += 6) {
    deltas.push({ type: 'delta', text: words.slice(i, i + 6).join('') })
  }
  return [
    context,
    ...deltas,
    {
      type: 'final',
      save_proof: null,
      answer,
      usage: { input_tokens: 3412, output_tokens: 286, latency_ms: 2140, cached: false },
    },
  ]
}

export function consentResponse(
  body: Schema<'ConsentRequest'>,
  status: Schema<'ConsentStatus'>,
): Schema<'ConsentResponse'> {
  const provider = body.provider ?? status.active_provider
  return {
    repo_id: REPO_ID,
    ai_consent: provider ? status.grants.some((g) => g.provider === provider) : status.grants.length > 0,
    provider: body.granted ? (body.provider ?? null) : null,
    model: body.granted ? (body.model ?? 'gemini-3.5-flash-lite') : null,
    updated_at: NOW,
    ai_consent_status: status,
  }
}

export function explainResponse(body: Schema<'ExplainRequest'>): Schema<'ExplainResponse'> {
  let target = 'Stage'
  if (body.path) target = body.path
  if (body.symbol_id) {
    const s = SYMBOLS.find((x) => x.id === body.symbol_id)
    target = s ? symbolRef(s).qualified_name : `symbol ${body.symbol_id}`
  }
  if (body.stage_id) target = `Learning stage: ${body.stage_id}`
  return {
    target,
    level: body.level ?? 'technical',
    ai_status: 'ready',
    ai_error: null,
    answer: { ...groundedAnswer, cached: true },
  }
}

export const savedAnswers: Schema<'SavedAnswer'>[] = [
  {
    id: 1,
    question: 'What happens when a task is created?',
    answer: { ...groundedAnswer, cached: true },
    created_at: '2026-12-13T09:58:20Z',
  },
]
