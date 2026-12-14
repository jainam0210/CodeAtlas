import type { Citation, ExportEnvelope, RepoDetail, Schema } from '@/api/types'

import { EDGES, NOW, SYMBOLS, fileById, symbolById } from './base'
import { graphResponse } from './graph'
import { architectureResponse, overviewResponse } from './insights'
import { interviewResponse, learningResponse } from './learning'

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

export function exportJson(kind: ExportEnvelope['kind'], repo: RepoDetail, saved: Schema<'SavedAnswer'>[], ratings?: Map<string, number>): ExportEnvelope {
  const common = {
    schema_version: 1,
    repo_id: repo.id,
    repo_name: repo.name,
    commit: repo.head_commit,
    generated_at: NOW,
    codeatlas_version: '0.1.0',
  }
  switch (kind) {
    case 'overview':
      return { ...common, kind, payload: { ...overviewResponse(false), repo_id: repo.id } }
    case 'architecture':
      return { ...common, kind, payload: { ...architectureResponse(false), repo_id: repo.id } }
    case 'dependencies':
      return {
        ...common,
        kind,
        payload: graphResponse({ view: 'file', focus: null, depth: 1, minConfidence: 'unresolved', maxNodes: 2000 }),
      }
    case 'learning':
      return { ...common, kind, payload: { ...learningResponse('beginner'), repo_id: repo.id } }
    case 'interview':
      return { ...common, kind, payload: { ...interviewResponse(null, false, ratings), repo_id: repo.id } }
    case 'saved_answers':
      return { ...common, kind, payload: saved }
    case 'normalized':
      return { ...common, kind, payload: normalized() }
  }
}

function citations(items: Citation[]) {
  return items.map((item) => `- \`${item.path}:${item.start_line}-${item.end_line}@${item.commit}\`\n`).join('')
}

export function exportMarkdown(body: ExportEnvelope): string {
  const header = `# ${body.repo_name} — ${body.kind.replaceAll('_', ' ')}\n\n_Exported by CodeAtlas ${body.codeatlas_version} from commit ${body.commit ?? 'unavailable'}. Fixture data._\n\n`
  switch (body.kind) {
    case 'overview':
      return header + '## Extracted from the repository\n\n' + (body.payload.extracted.description ?? '') + '\n\n' +
        body.payload.extracted.endpoints.map(({ method, path, evidence }) => `- ${method} ${path} (\`${evidence.path}:${evidence.line}@${body.commit}\`)\n`).join('')
    case 'architecture':
      return header + body.payload.subsystems.map((item) => `- ${item.name} (\`${item.path}\`) · ${item.layer} · ${item.layer_evidence}\n`).join('')
    case 'dependencies': {
      const ids = new Map(body.payload.nodes.map((node, index) => [node.id, `n${index}`]))
      return header + '```mermaid\ngraph LR\n' +
        body.payload.nodes.map((node) => `  ${ids.get(node.id)}["${node.label}"]\n`).join('') +
        body.payload.edges.map((edge) => `  ${ids.get(edge.source)} -->|${edge.confidence}| ${ids.get(edge.target)}\n`).join('') + '```\n'
    }
    case 'learning':
      return header + body.payload.stages.map((stage) => `## ${stage.title}\n\n` +
        stage.reading_order.map((item) => `${item.order}. \`${item.path}\` — ${item.reason}\n`).join('') + '\n').join('')
    case 'interview':
      return header + body.payload.questions.map((item) => `## ${item.question}\n\n${item.deterministic_answer ?? item.probing}\n\n${citations(item.evidence)}\n`).join('')
    case 'saved_answers':
      return header + body.payload.map((item) => `## ${item.question}\n\n${item.answer.answer_markdown}\n\n${citations(item.answer.citations)}\n`).join('')
    case 'normalized':
      throw new Error('Normalized index exports are JSON only.')
  }
}
