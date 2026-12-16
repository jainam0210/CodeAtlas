import type { JobEvent, Schema } from '@/api/types'

import { COMMIT, EARLIER, LOCAL_REPO_ID, NOW, REPO_ID } from './base'

export const repoSummaries: Schema<'RepoSummary'>[] = [
  {
    id: REPO_ID,
    name: 'taskboard',
    source_kind: 'url',
    source: 'https://github.com/example-org/taskboard',
    branch: null,
    default_branch: 'main',
    head_commit: COMMIT,
    status: 'ready',
    error: null,
    created_at: '2026-12-12T16:02:11Z',
    updated_at: NOW,
  },
  {
    id: LOCAL_REPO_ID,
    name: 'notes-cli',
    source_kind: 'local',
    source: '/home/dev/projects/notes-cli',
    branch: null,
    default_branch: null,
    head_commit: null,
    status: 'error',
    error: 'Directory is not readable: permission denied for /home/dev/projects/notes-cli/src',
    created_at: '2026-12-13T09:40:03Z',
    updated_at: '2026-12-13T09:40:05Z',
  },
]

export const lastRun: Schema<'IndexRunSummary'> = {
  id: 7,
  kind: 'incremental',
  status: 'succeeded',
  started_at: EARLIER,
  finished_at: '2026-12-13T10:12:44Z',
  commit: COMMIT,
  files_added: 1,
  files_modified: 2,
  files_deleted: 0,
  files_renamed: 0,
  duration_ms: 2870,
  peak_rss_mb: 182.4,
  peak_process_tree_rss_mb: 204.1,
  error: null,
}

/** Mirrors the backend: consent counts only for the provider that is active now. */
export function consentStatus(
  active: Schema<'ProviderName'> | null,
  grants: Schema<'ConsentGrant'>[],
): Schema<'ConsentStatus'> {
  const granted = grants.some((g) => g.provider === active)
  const needsReconsent = active !== null && !granted && grants.length > 0
  let detail: string | null = null
  if (!active) detail = 'No AI provider is selected. Choose one in Settings.'
  else if (needsReconsent) detail = `Consent was given for another provider. Grant consent for ${active} first.`
  else if (!granted) detail = `AI consent has not been granted for this repository and ${active}.`
  return { active_provider: active, granted, needs_reconsent: needsReconsent, detail, grants, embedding_model_grant: null }
}

export const repoDetail: Schema<'RepoDetail'> = {
  ...repoSummaries[0]!,
  local_path: '/home/dev/.local/share/codeatlas/repos/taskboard-3f9a1c2e/src',
  ai_consent: false,
  ai_consent_status: consentStatus(null, []),
  stats: {
    files: 11,
    files_skipped: 1,
    loc: 214,
    bytes: 6893,
    symbols: 17,
    edges: 24,
    edges_unresolved: 2,
    endpoints: 3,
    chunks: 31,
    embedded_chunks: 31,
    commits: 48,
    languages: [
      { language: 'python', tier: 'deep', files: 6, loc: 131, bytes: 4120 },
      { language: 'typescript', tier: 'deep', files: 1, loc: 19, bytes: 520 },
      { language: 'tsx', tier: 'deep', files: 1, loc: 14, bytes: 401 },
      { language: 'markdown', tier: 'basic', files: 1, loc: 9, bytes: 287 },
      { language: 'toml', tier: 'basic', files: 1, loc: 8, bytes: 244 },
      { language: 'json', tier: 'basic', files: 1, loc: 6, bytes: 255 },
    ],
  },
  capabilities: {
    git: true,
    git_reason: null,
    git_last_commit: COMMIT,
    semantic_search: true,
    semantic_reason: null,
  },
  last_run: lastRun,
  active_job_id: null,
}

export const localRepoDetail: Schema<'RepoDetail'> = {
  ...repoSummaries[1]!,
  local_path: '/home/dev/projects/notes-cli',
  ai_consent: false,
  ai_consent_status: consentStatus(null, []),
  stats: null,
  capabilities: {
    git: false,
    git_last_commit: null,
    git_reason: 'This directory is not a git repository, so history features are hidden.',
    semantic_search: false,
    semantic_reason: 'No index yet.',
  },
  last_run: {
    ...lastRun,
    id: 9,
    kind: 'full',
    status: 'failed',
    started_at: '2026-12-13T09:40:03Z',
    finished_at: '2026-12-13T09:40:05Z',
    commit: null,
    files_added: 0,
    files_modified: 0,
    duration_ms: 1840,
    peak_rss_mb: 96.1,
    error: 'Directory is not readable: permission denied for /home/dev/projects/notes-cli/src',
  },
  active_job_id: null,
}

const PHASES: Schema<'JobPhase'>[] = [
  'clone',
  'discover',
  'parse',
  'git',
  'resolve',
  'analyze',
  'chunk',
  'embed',
]

export function makeJob(id: number, repoId: string, overrides: Partial<Schema<'Job'>> = {}) {
  const job: Schema<'Job'> = {
    id,
    repo_id: repoId,
    kind: 'full',
    status: 'running',
    phase: 'parse',
    phases: PHASES,
    progress: { phase: 'parse', done: 4, total: 11 },
    errors: [],
    started_at: NOW,
    finished_at: null,
    commit: COMMIT,
    files_added: 0,
    files_modified: 0,
    files_deleted: 0,
    files_renamed: 0,
    duration_ms: null,
    peak_rss_mb: null,
    peak_process_tree_rss_mb: null,
    error: null,
    ...overrides,
  }
  return job
}

export const finishedJob = makeJob(7, REPO_ID, {
  kind: 'incremental',
  status: 'succeeded',
  phase: null,
  phases: PHASES.filter((p) => p !== 'clone'),
  progress: { phase: null, done: 11, total: 11 },
  started_at: EARLIER,
  finished_at: '2026-12-13T10:12:44Z',
  files_added: 1,
  files_modified: 2,
  duration_ms: 2870,
  peak_rss_mb: 182.4,
  peak_process_tree_rss_mb: 204.1,
})

/** A complete event sequence for one full index job (streamed with delays by MSW). */
export function jobEventSequence(jobId: number, repoId: string, kind: Schema<'RunKind'> = 'full', clone = true): JobEvent[] {
  const events: JobEvent[] = []
  const totals: Record<Schema<'JobPhase'>, number> = {
    clone: 1,
    discover: 12,
    parse: 11,
    resolve: 11,
    analyze: 1,
    chunk: 11,
    embed: 31,
    git: 48,
  }
  const phases = PHASES.filter((phase) => clone || phase !== 'clone')
  for (const phase of phases) {
    const total = totals[phase]
    events.push({ type: 'phase', job_id: jobId, phase, progress: { phase, done: 0, total } })
    events.push({
      type: 'progress',
      job_id: jobId,
      progress: { phase, done: total, total },
      current_path: phase === 'parse' ? 'backend/taskboard/services/tasks.py' : null,
    })
    if (phase === 'discover') {
      events.push({
        type: 'file_error',
        job_id: jobId,
        error: {
          path: 'backend/.env',
          phase: 'discover',
          message: 'secret-like file: indexed as metadata only',
        },
      })
    }
  }
  events.push({
    type: 'done',
    job: makeJob(jobId, repoId, {
      kind,
      phases,
      status: 'succeeded',
      phase: null,
      progress: { phase: null, done: 48, total: 48 },
      errors: [
        {
          path: 'backend/.env',
          phase: 'discover',
          message: 'secret-like file: indexed as metadata only',
        },
      ],
      finished_at: NOW,
      files_added: 11,
      duration_ms: 6120,
      peak_rss_mb: 241.7,
    }),
  })
  return events
}
