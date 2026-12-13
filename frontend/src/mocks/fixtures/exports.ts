import type { ExportEnvelope, Schema } from '@/api/types'

import { COMMIT, EDGES, NOW, REPO_ID, SHORT_COMMIT, SYMBOLS, fileById, symbolById } from './base'
import { savedAnswers } from './ai'
import { graphResponse } from './graph'
import { architectureResponse, overviewResponse } from './insights'
import { interviewResponse, learningResponse } from './learning'

const common = {
  schema_version: 1,
  repo_id: REPO_ID,
  repo_name: 'taskboard',
  commit: COMMIT,
  generated_at: NOW,
  codeatlas_version: '0.1.0',
}

function normalized(): Schema<'NormalizedIndex'> {
  const name = (id: string | null, fallback: string) => {
    if (!id) return fallback
    const [kind, raw] = id.split(':') as [string, string]
    if (kind === 'file') return fileById(Number(raw)).path
    if (kind === 'symbol') return symbolById(Number(raw))?.qualifiedName ?? fallback
    return fallback
  }
  return {
    symbols: SYMBOLS.map((s) => ({
      path: fileById(s.fileId).path,
      qualified_name: s.qualifiedName,
      kind: s.kind,
      start_line: s.start,
      start_col: 0,
      end_line: s.end,
      end_col: 0,
    })).sort((a, b) => a.path.localeCompare(b.path) || a.qualified_name.localeCompare(b.qualified_name)),
    edges: EDGES.map((e) => ({
      type: e.type,
      src: name(e.src, e.src),
      dst: name(e.dst, e.dstName),
      confidence: e.confidence,
    })).sort((a, b) => a.type.localeCompare(b.type) || a.src.localeCompare(b.src) || a.dst.localeCompare(b.dst)),
  }
}

export function exportJson(kind: ExportEnvelope['kind']): ExportEnvelope {
  switch (kind) {
    case 'overview':
      return { ...common, kind, payload: overviewResponse(false) }
    case 'architecture':
      return { ...common, kind, payload: architectureResponse(false) }
    case 'dependencies':
      return {
        ...common,
        kind,
        payload: graphResponse({ view: 'file', focus: null, depth: 1, minConfidence: 'unresolved', maxNodes: 2000 }),
      }
    case 'learning':
      return { ...common, kind, payload: learningResponse('beginner') }
    case 'interview':
      return { ...common, kind, payload: interviewResponse(null, false) }
    case 'saved_answers':
      return { ...common, kind, payload: savedAnswers }
    case 'normalized':
      return { ...common, kind, payload: normalized() }
  }
}

export function exportMarkdown(kind: ExportEnvelope['kind']): string {
  const header = `# taskboard — ${kind.replace('_', ' ')}\n\n_Exported by CodeAtlas 0.1.0 from commit ${SHORT_COMMIT}. Fixture data._\n\n`
  if (kind === 'dependencies') {
    return (
      header +
      '```mermaid\ngraph LR\n  main.py --> routes.py\n  main.py --> session.py\n  routes.py --> tasks.py\n' +
      '  routes.py --> session.py\n  tasks.py --> models.py\n  session.py --> models.py\n```\n'
    )
  }
  return (
    header +
    '## Extracted from the repository\n\n' +
    '- Entry point: `backend/taskboard/main.py:22@' + SHORT_COMMIT + '`\n' +
    '- Endpoints: GET /api/tasks, POST /api/tasks, GET /api/tasks/{task_id} ' +
    '(`backend/taskboard/api/routes.py:11-33@' + SHORT_COMMIT + '`)\n'
  )
}
