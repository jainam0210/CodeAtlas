import type { Schema } from '@/api/types'

import { ENDPOINTS, REPO_ID, SHORT_COMMIT, citation, fileById, nodeLabel } from './base'
import { groundedAnswer } from './ai'

const ev = (path: string, line: number | null, excerpt: string | null = null): Schema<'Evidence'> => ({
  path,
  line,
  end_line: null,
  excerpt,
})

const aiInterpretation: Schema<'AIInterpretation'> = {
  purpose: {
    title: 'Purpose',
    text: 'A small task tracker exposing a JSON API for creating and listing tasks.',
    confidence: 'likely', supported: true,
    citations: [citation('C1', 'backend/taskboard/api/routes.py', 11, 33, null)],
  },
  architectural_style: {
    title: 'Architectural style',
    text: 'Layered: HTTP routes delegate to a service class that uses ORM models.',
    confidence: 'likely', supported: true,
    citations: [
      citation('C1', 'backend/taskboard/api/routes.py', 18, 23, 'taskboard.api.routes.create_task'),
      citation('C2', 'backend/taskboard/services/tasks.py', 14, 37, 'taskboard.services.tasks.TaskService'),
    ],
  },
  patterns: [
    {
      title: 'Dependency injection of sessions',
      text: 'Routes receive a database session through FastAPI `Depends(get_session)`.',
      confidence: 'likely', supported: true,
      citations: [citation('C3', 'backend/taskboard/db/session.py', 12, 18, 'taskboard.db.session.get_session')],
    },
  ],
  not_enough_evidence: ['Authentication', 'Deployment topology'],
  answer: { ...groundedAnswer, cached: true },
}

export function overviewResponse(withAi: boolean, groupDepth?: number): Schema<'OverviewResponse'> {
  return {
    repo_id: REPO_ID,
    commit: SHORT_COMMIT,
    extracted: {
      description:
        'A tiny task tracker: a FastAPI backend with SQLite storage and a React web client.',
      description_evidence: ev('README.md', 3),
      languages: [
        { language: 'python', tier: 'deep', files: 6, loc: 131, bytes: 4120, share: 0.66 },
        { language: 'typescript', tier: 'deep', files: 1, loc: 19, bytes: 520, share: 0.1 },
        { language: 'tsx', tier: 'deep', files: 1, loc: 14, bytes: 401, share: 0.07 },
        { language: 'markdown', tier: 'basic', files: 1, loc: 9, bytes: 287, share: 0.05 },
        { language: 'toml', tier: 'basic', files: 1, loc: 8, bytes: 244, share: 0.04 },
        { language: 'json', tier: 'basic', files: 1, loc: 6, bytes: 255, share: 0.03 },
      ],
      frameworks: [
        { name: 'FastAPI', category: 'web', version_spec: '>=0.110', evidence: [ev('backend/pyproject.toml', 4)] },
        { name: 'SQLAlchemy', category: 'orm', version_spec: '>=2.0', evidence: [ev('backend/pyproject.toml', 4)] },
        { name: 'pytest', category: 'testing', version_spec: '>=8', evidence: [ev('backend/pyproject.toml', 7)] },
        { name: 'React', category: 'ui', version_spec: '^19.0.0', evidence: [ev('web/package.json', 4)] },
        { name: 'Vite', category: 'build', version_spec: '^6.0.0', evidence: [ev('web/package.json', 5)] },
      ],
      structure: [
        {
          path: 'backend',
          kind: 'dir',
          files: 7,
          children: [
            { path: 'backend/taskboard', kind: 'dir', files: 5, children: [] },
            { path: 'backend/tests', kind: 'dir', files: 1, children: [] },
            { path: 'backend/pyproject.toml', kind: 'file', files: 1, children: [] },
          ],
        },
        {
          path: 'web',
          kind: 'dir',
          files: 3,
          children: [
            { path: 'web/src', kind: 'dir', files: 2, children: [] },
            { path: 'web/package.json', kind: 'file', files: 1, children: [] },
          ],
        },
        { path: 'README.md', kind: 'file', files: 1, children: [] },
      ],
      major_modules: architectureResponse(false, groupDepth).subsystems
        .filter((system) => system.layer !== 'tests')
        .sort((a, b) => b.pagerank - a.pagerank)
        .map(({ id, name, files, pagerank, layer }) => ({ id, name, files, pagerank, layer })),
      important_files: [
        { path: 'backend/taskboard/db/models.py', reasons: ['highest PageRank'], pagerank: 0.198 },
        { path: 'backend/taskboard/services/tasks.py', reasons: ['high PageRank', 'covered by tests'], pagerank: 0.164 },
        { path: 'backend/taskboard/api/routes.py', reasons: ['defines 3 endpoints'], pagerank: 0.112 },
        { path: 'backend/taskboard/main.py', reasons: ['entry point'], pagerank: 0.071 },
      ],
      entry_points: [
        { kind: 'python_main', target: ev('backend/taskboard/main.py', 8), label: 'python -m taskboard.main', command: null, evidence: ev('backend/taskboard/main.py', 22, 'if __name__ == "__main__":') },
        { kind: 'project_script', target: null, label: 'taskboard', command: 'taskboard = "taskboard.main:app"', evidence: ev('backend/pyproject.toml', 10) },
        { kind: 'package_start', target: null, label: 'npm run dev', command: 'vite', evidence: ev('web/package.json', 3) },
      ],
      endpoints: ENDPOINTS.map((e) => ({
        id: e.id,
        framework: e.framework,
        method: e.method,
        path: e.path,
        handler: `symbol:${e.handlerId}`,
        handler_label: nodeLabel(`symbol:${e.handlerId}`),
        evidence: ev(fileById(e.fileId).path, e.line),
      })),
      config_files: ['backend/pyproject.toml', 'web/package.json', 'backend/.env'],
      external_dependencies: [
        { name: 'fastapi', ecosystem: 'pypi', category: 'web-framework', version_spec: '>=0.110', declaration_scopes: null, importers: 2, evidence: [ev('backend/pyproject.toml', 4)] },
        { name: 'sqlalchemy', ecosystem: 'pypi', category: 'db-driver', version_spec: '>=2.0', declaration_scopes: null, importers: 2, evidence: [ev('backend/pyproject.toml', 4)] },
        { name: 'uvicorn', ecosystem: 'pypi', category: null, version_spec: '>=0.29', declaration_scopes: null, importers: 1, evidence: [ev('backend/pyproject.toml', 4)] },
        { name: 'react', ecosystem: 'npm', category: null, version_spec: '^19.0.0', declaration_scopes: null, importers: 1, evidence: [ev('web/package.json', 4)] },
      ],
      test_directories: ['backend/tests'],
      build_instructions: [
        {
          source: 'readme',
          title: 'Run',
          text: 'pip install -e backend\nuvicorn taskboard.main:app --reload\ncd web && npm install && npm run dev',
          evidence: ev('README.md', 5),
        },
        { source: 'manifest_script', title: 'npm run build', text: 'tsc -b && vite build', evidence: ev('web/package.json', 3) },
      ],
      cycles: [],
      changed_evidence_files: null,
      starting_points: [
        { path: 'backend/taskboard/main.py', reason: 'Application entry point; mounts the routes.' },
        { path: 'backend/taskboard/api/routes.py', reason: 'All HTTP endpoints are declared here.' },
        { path: 'backend/taskboard/services/tasks.py', reason: 'Core task logic used by every route.' },
      ],
    },
    ai_status: withAi ? 'ready' : 'not_requested',
    ai_error: null,
    ai: withAi ? aiInterpretation : null,
  }
}

export function architectureResponse(withAi: boolean, groupDepth = 2): Schema<'ArchitectureResponse'> {
  const facts: Schema<'ArchitectureResponse'> = {
    repo_id: REPO_ID,
    commit: SHORT_COMMIT,
    group_depth: 3,
    subsystems: [
      { id: 'subsystem:backend/taskboard/api', name: 'api', path: 'backend/taskboard/api', files: 1, loc: 24, layer: 'interface', layer_evidence: 'directory name "api"', pagerank: 0.112, depth: 0, depends_on: ['subsystem:backend/taskboard/services', 'subsystem:backend/taskboard/db'] },
      { id: 'subsystem:backend/taskboard/services', name: 'services', path: 'backend/taskboard/services', files: 1, loc: 29, layer: 'domain', layer_evidence: 'directory name "services"', pagerank: 0.164, depth: 1, depends_on: ['subsystem:backend/taskboard/db'] },
      { id: 'subsystem:backend/taskboard/db', name: 'db', path: 'backend/taskboard/db', files: 2, loc: 33, layer: 'persistence', layer_evidence: 'directory name "db"', pagerank: 0.341, depth: 2, depends_on: [] },
      { id: 'subsystem:web/src', name: 'web', path: 'web/src', files: 2, loc: 33, layer: 'interface', layer_evidence: 'imports only UI modules', pagerank: 0.13, depth: 0, depends_on: [] },
      { id: 'subsystem:backend/tests', name: 'tests', path: 'backend/tests', files: 1, loc: 12, layer: 'tests', layer_evidence: 'test directory', pagerank: 0.031, depth: 0, depends_on: ['subsystem:backend/taskboard/services'] },
    ],
    layers: [
      { name: 'interface', order: 0, subsystems: ['subsystem:backend/taskboard/api', 'subsystem:web/src'] },
      { name: 'domain', order: 1, subsystems: ['subsystem:backend/taskboard/services'] },
      { name: 'persistence', order: 2, subsystems: ['subsystem:backend/taskboard/db'] },
      { name: 'tests', order: 3, subsystems: ['subsystem:backend/tests'] },
    ],
    violations: [],
    integrations: [
      { category: 'db-driver', externals: ['sqlalchemy'], used_by: ['subsystem:backend/taskboard/db'] },
      { category: 'web-framework', externals: ['fastapi'], used_by: ['subsystem:backend/taskboard/api'] },
    ],
    cycles: [],
    ai_status: withAi ? 'ready' : 'not_requested',
    ai_error: null,
    ai: withAi ? aiInterpretation : null,
  }
  return regroup(facts, groupDepth)
}

/** Mirror the backend's `group_depth`: subsystems are directory prefixes that many levels deep. */
function regroup(arch: Schema<'ArchitectureResponse'>, depth: number): Schema<'ArchitectureResponse'> {
  if (depth === arch.group_depth) return arch
  const merged = new Map<string, Schema<'Subsystem'>>()
  const ids = new Map<string, string>()
  for (const system of [...arch.subsystems].sort((a, b) => b.pagerank - a.pagerank)) {
    const path = system.path.split('/').slice(0, depth).join('/')
    const id = 'subsystem:' + path
    ids.set(system.id, id)
    const current = merged.get(id)
    if (current) {
      current.files += system.files
      current.loc += system.loc
      current.pagerank += system.pagerank
    } else {
      merged.set(id, { ...system, id, name: path.split('/').at(-1) ?? path, path, depends_on: [] })
    }
  }
  for (const system of arch.subsystems) {
    const id = ids.get(system.id)!
    const group = merged.get(id)!
    for (const original of system.depends_on) {
      const target = ids.get(original)!
      if (target !== id && !group.depends_on.includes(target)) group.depends_on.push(target)
    }
  }
  const subsystems = [...merged.values()]
  const layers = arch.layers
    .map((layer) => ({ ...layer, subsystems: subsystems.filter((system) => system.layer === layer.name).map((system) => system.id) }))
    .filter((layer) => layer.subsystems.length > 0)
  const integrations = arch.integrations.map((item) => ({
    ...item,
    used_by: [...new Set(item.used_by.map((id) => ids.get(id)!))],
  }))
  return { ...arch, group_depth: depth, subsystems, layers, integrations }
}

export const hotspots: Schema<'HotspotList'> = {
  items: [
    { path: 'backend/taskboard/services/tasks.py', commits_12m: 14, commits_total: 17, loc: 29, symbols: 5, churn_norm: 1, size_norm: 0.88, score: 0.88, last_modified: '2026-12-11T18:22:04Z' },
    { path: 'backend/taskboard/api/routes.py', commits_12m: 11, commits_total: 13, loc: 24, symbols: 3, churn_norm: 0.79, size_norm: 0.73, score: 0.57, last_modified: '2026-12-10T09:01:44Z' },
    { path: 'web/src/App.tsx', commits_12m: 9, commits_total: 9, loc: 14, symbols: 1, churn_norm: 0.64, size_norm: 0.42, score: 0.27, last_modified: '2026-12-09T15:30:12Z' },
    { path: 'backend/taskboard/db/models.py', commits_12m: 4, commits_total: 6, loc: 16, symbols: 2, churn_norm: 0.29, size_norm: 0.48, score: 0.14, last_modified: '2026-11-02T11:45:00Z' },
  ],
  window_months: 12,
  commits_analyzed: 48,
  history_truncated: false,
}

const COMMITS: Schema<'CommitInfo'>[] = [
  { sha: '9c41e7b2d5a8f03c6e1b74d2a9f5c8e0b3d61a47', committed_at: '2026-12-11T18:22:04Z', subject: 'Reject blank task titles', files_changed: 2, added: null, deleted: null, change_type: null, old_path: null },
  { sha: '51d0a3e9c2b74f16a8e5d3c07b9f2e41a6c8d5b0', committed_at: '2026-12-10T09:01:44Z', subject: 'Add GET /tasks/{id}', files_changed: 3, added: null, deleted: null, change_type: null, old_path: null },
  { sha: 'e83b2c57f1a94d06b7c2e8f53a1d9b40c6e7f218', committed_at: '2026-12-09T15:30:12Z', subject: 'Web: optimistic task insert', files_changed: 1, added: null, deleted: null, change_type: null, old_path: null },
  { sha: '2fa61d8c4e3b97a05d1c6f82b4e9a73d0c5b8e16', committed_at: '2026-11-02T11:45:00Z', subject: '<b>Migrate</b> models to SQLAlchemy 2.0 style', files_changed: 4, added: null, deleted: null, change_type: null, old_path: null },
]

export function gitHistory(path: string | null, page: number, pageSize: number): Schema<'CommitPage'> {
  const items = path
    ? COMMITS.slice(0, 2).map((c, i) => ({ ...c, added: 12 - i * 5, deleted: 3 + i, change_type: 'M' as const }))
    : COMMITS
  return {
    page,
    page_size: pageSize,
    total: items.length,
    path,
    stats: path
      ? {
          path,
          commits: 17,
          lines_added: 141,
          lines_deleted: 98,
          first_seen: '2026-06-03T08:12:00Z',
          last_modified: '2026-12-11T18:22:04Z',
          distinct_authors: 3,
          line_counts_complete: true,
        }
      : null,
    items: items.slice((page - 1) * pageSize, page * pageSize),
  }
}

export function cochange(path: string | null, limit: number): Schema<'CochangeList'> {
  const items: Schema<'CochangePair'>[] = [
    { path: 'backend/taskboard/services/tasks.py', other: 'backend/taskboard/api/routes.py', support: 9, confidence: 0.64, reverse_confidence: 0.82 },
    { path: 'backend/taskboard/services/tasks.py', other: 'backend/tests/test_tasks.py', support: 7, confidence: 0.5, reverse_confidence: 0.88 },
    { path: 'web/src/api.ts', other: 'web/src/App.tsx', support: 5, confidence: 0.71, reverse_confidence: 0.56 },
    { path: 'backend/taskboard/api/routes.py', other: 'web/src/api.ts', support: 4, confidence: 0.36, reverse_confidence: 0.57 },
  ]
  return {
    path,
    items: (path ? items.filter((p) => p.path === path || p.other === path) : items).slice(0, limit),
    min_support: 3,
  }
}

export function activity(weeks: number | null): Schema<'ActivityResponse'> {
  const counts = [0, 2, 1, 0, 3, 5, 2, 0, 0, 1, 4, 6, 3, 2, 0, 1, 2, 4, 7, 5]
  const all = counts.map((c, i) => {
    const d = new Date(Date.UTC(2026, 7, 3) + i * 7 * 86_400_000)
    return { week_start: d.toISOString().slice(0, 10), commits: c, files_changed: c * 2 }
  })
  const series = weeks ? all.slice(-weeks) : all
  return {
    weeks: series,
    first_commit: '2026-06-03T08:12:00Z',
    last_commit: '2026-12-11T18:22:04Z',
    total_commits: 48,
  }
}
