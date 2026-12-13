import type { Schema } from '@/api/types'

import { NOW, REPO_ID, SHORT_COMMIT, SYMBOLS, citation, symbolRef } from './base'
import { groundedAnswer } from './ai'
import { callPaths } from './graph'

const STAGES: [Schema<'StageKey'>, string, string[]][] = [
  ['purpose', 'Purpose', ['State what problem taskboard solves', 'Name its two deliverables']],
  ['stack', 'Technology stack', ['List the web, ORM and UI frameworks and where they are declared']],
  ['entry_points', 'Entry points', ['Find how the API process starts', 'Find how the web client starts']],
  ['major_components', 'Major components', ['Explain the api → services → db layering']],
  ['core_domain', 'Core domain logic', ['Explain task creation rules in TaskService']],
  ['execution_paths', 'Key execution paths', ['Trace POST /api/tasks from route to database']],
  ['persistence_integrations', 'Persistence and integrations', ['Describe the Task model and session lifecycle']],
  ['testing_errors', 'Testing and error handling', ['Find which behaviours the tests cover', 'Find how 404s are produced']],
  ['algorithms', 'Important algorithms', ['Identify ordering logic in list_tasks']],
  ['tradeoffs', 'Trade-offs', ['Discuss SQLite and synchronous handlers as design choices']],
]

const sym = (id: number) => symbolRef(SYMBOLS.find((s) => s.id === id)!)

function quiz(stage: string): Schema<'QuizQuestion'>[] {
  if (stage === 'major_components') {
    return [
      {
        id: 'quiz:major_components:1',
        origin: 'graph',
        question: 'Which module imports backend/taskboard/db/models.py?',
        options: [
          { id: 'a', text: 'backend/taskboard/services/tasks.py' },
          { id: 'b', text: 'web/src/api.ts' },
          { id: 'c', text: 'backend/taskboard/main.py' },
        ],
        multiple: false,
        evidence: [citation('E1', 'backend/taskboard/services/tasks.py', 5, 5, null)],
      },
    ]
  }
  if (stage === 'execution_paths') {
    return [
      {
        id: 'quiz:execution_paths:1',
        origin: 'graph',
        question: 'Which endpoint is handled by `create_task`?',
        options: [
          { id: 'a', text: 'GET /api/tasks' },
          { id: 'b', text: 'POST /api/tasks' },
          { id: 'c', text: 'GET /api/tasks/{task_id}' },
        ],
        multiple: false,
        evidence: [citation('E1', 'backend/taskboard/api/routes.py', 18, 19, 'taskboard.api.routes.create_task')],
      },
    ]
  }
  return []
}

export function learningResponse(level: Schema<'Level'>): Schema<'LearningResponse'> {
  const stages: Schema<'Stage'>[] = STAGES.map(([key, title, objectives], i) => ({
    id: key,
    key,
    order: i + 1,
    title,
    objectives,
    reading_order:
      key === 'entry_points'
        ? [
            { order: 1, path: 'backend/taskboard/main.py', reason: 'Entry point (__main__ and app factory)', subsystem: 'backend/taskboard' },
            { order: 2, path: 'web/src/App.tsx', reason: 'Web client root component', subsystem: 'web/src' },
          ]
        : [
            { order: 1, path: 'backend/taskboard/api/routes.py', reason: 'Interface layer, depth 0', subsystem: 'backend/taskboard/api' },
            { order: 2, path: 'backend/taskboard/services/tasks.py', reason: 'Domain layer, highest PageRank in group', subsystem: 'backend/taskboard/services' },
            { order: 3, path: 'backend/taskboard/db/models.py', reason: 'Persistence layer', subsystem: 'backend/taskboard/db' },
          ],
    key_symbols: key === 'core_domain' ? [sym(6), sym(8)] : [sym(1)],
    call_paths: key === 'execution_paths' ? callPaths('symbol:3', 'symbol:10').paths : [],
    prerequisites:
      key === 'stack'
        ? [
            { name: 'HTTP routing and dependency injection', description: 'How FastAPI maps requests to functions and injects parameters.', triggered_by: ['FastAPI'], general_knowledge: true },
            { name: 'ORM sessions', description: 'Unit-of-work pattern used by SQLAlchemy sessions.', triggered_by: ['SQLAlchemy'], general_knowledge: true },
          ]
        : [],
    exercises:
      key === 'execution_paths'
        ? [
            { id: 'exercise:execution_paths:trace', kind: 'trace', prompt: 'Trace the calls from create_task (route) to the Task model.', target: 'symbol:3', answer_format: 'path', deterministic_check: true, hint: 'Start in routes.py at the POST decorator.' },
            { id: 'exercise:execution_paths:impact', kind: 'predict_impact', prompt: 'Which files are potentially impacted if models.py changes?', target: 'file:4', answer_format: 'nodes', deterministic_check: true, hint: null },
          ]
        : key === 'entry_points'
          ? [{ id: 'exercise:entry_points:locate', kind: 'locate', prompt: 'Locate the function that builds the FastAPI app.', target: null, answer_format: 'node', deterministic_check: true, hint: 'It is called at import time.' }]
          : [],
    quizzes: quiz(key),
    status: i === 0 ? 'completed' : i === 1 ? 'in_progress' : 'not_started',
    walkthrough_cached: { beginner: i === 0, technical: false },
  }))
  return {
    repo_id: REPO_ID,
    commit: SHORT_COMMIT,
    level,
    stages,
    completed_items: 1,
    total_items: stages.length + 5,
    ai_status: 'not_requested',
    ai_error: null,
  }
}

const ANSWERS: Record<string, string[]> = {
  'quiz:major_components:1': ['a'],
  'quiz:execution_paths:1': ['b'],
  'exercise:entry_points:locate': ['symbol:1'],
  'exercise:execution_paths:trace': ['symbol:3', 'symbol:8', 'symbol:10'],
  'exercise:execution_paths:impact': ['file:3', 'file:5', 'file:2', 'file:6', 'file:1'],
}

export function progressResponse(body: Schema<'ProgressRequest'>): Schema<'ProgressResponse'> {
  const expected = ANSWERS[body.item_id] ?? null
  if (!body.answer) {
    return {
      item_id: body.item_id,
      kind: body.kind,
      status: body.status ?? 'in_progress',
      score: null,
      correct: null,
      expected: null,
      explanation: null,
      evidence: [],
      updated_at: NOW,
    }
  }
  const correct =
    expected !== null &&
    expected.length === body.answer.length &&
    expected.every((v) => body.answer!.includes(v))
  return {
    item_id: body.item_id,
    kind: body.kind,
    status: correct ? 'correct' : 'incorrect',
    score: correct ? 1 : 0,
    correct,
    expected,
    explanation: correct
      ? 'Matches the dependency graph.'
      : 'Compare with the import and call edges shown in the evidence.',
    evidence: [citation('E1', 'backend/taskboard/api/routes.py', 18, 23, 'taskboard.api.routes.create_task')],
    updated_at: NOW,
  }
}

const QUESTIONS: Schema<'InterviewQuestion'>[] = [
  {
    id: 'architecture:1',
    category: 'architecture',
    question: 'Walk me through what happens when a client creates a task.',
    probing: 'Whether you can trace a request across layers and name the responsibilities.',
    established: true,
    deterministic_answer:
      'POST /api/tasks is handled by routes.create_task, which calls TaskService.create_task; that validates the title and persists a Task through the session.',
    evidence: [
      citation('C1', 'backend/taskboard/api/routes.py', 18, 23, 'taskboard.api.routes.create_task'),
      citation('C2', 'backend/taskboard/services/tasks.py', 26, 34, 'taskboard.services.tasks.TaskService.create_task'),
    ],
    answer: null,
    followups: ['Why put validation in the service rather than the route?'],
    related_stage: 'execution_paths',
    last_rating: 2,
  },
  {
    id: 'database_design:1',
    category: 'database_design',
    question: 'Why SQLite, and what would change for multiple API instances?',
    probing: 'Understanding of storage trade-offs and concurrency limits.',
    established: true,
    deterministic_answer: 'The engine URL is sqlite:///taskboard.db, a single local file.',
    evidence: [citation('C1', 'backend/taskboard/db/session.py', 8, 8, null)],
    answer: null,
    followups: ['How would you run migrations?'],
    related_stage: 'persistence_integrations',
    last_rating: null,
  },
  {
    id: 'concurrency:1',
    category: 'concurrency',
    question: 'How does the service handle concurrent writes?',
    probing: 'Awareness of transaction isolation and locking.',
    established: false,
    deterministic_answer: null,
    evidence: [],
    answer: null,
    followups: [],
    related_stage: null,
    last_rating: null,
  },
]

export function interviewResponse(
  category: Schema<'InterviewCategory'> | null,
  withAi: boolean,
): Schema<'InterviewResponse'> {
  const questions = QUESTIONS.filter((q) => !category || q.category === category).map((q) =>
    withAi && q.established ? { ...q, answer: { ...groundedAnswer, cached: true } } : q,
  )
  return {
    repo_id: REPO_ID,
    commit: SHORT_COMMIT,
    category,
    questions,
    weak_areas: [
      {
        category: 'architecture',
        average_rating: 2,
        ratings: 1,
        related_stages: ['major_components', 'execution_paths'],
        related_files: ['backend/taskboard/api/routes.py', 'backend/taskboard/services/tasks.py'],
      },
    ],
    ai_status: withAi ? 'ready' : 'not_requested',
    ai_error: null,
  }
}

export function gradeResponse(body: Schema<'GradeRequest'>): Schema<'GradeResponse'> {
  return {
    question_id: body.question_id,
    ai_status: 'ready',
    ai_error: null,
    score: 3,
    rubric: [
      { criterion: 'Names the route handler', met: 'yes', comment: 'Mentions create_task.', citations: [citation('C1', 'backend/taskboard/api/routes.py', 18, 23, null)] },
      { criterion: 'Explains validation', met: 'partly', comment: 'Mentions validation but not the empty-title rule.', citations: [citation('C2', 'backend/taskboard/services/tasks.py', 28, 30, null)] },
      { criterion: 'Describes persistence', met: 'no', comment: 'Does not mention the session commit.', citations: [] },
    ],
    feedback: { ...groundedAnswer, cached: false },
  }
}
