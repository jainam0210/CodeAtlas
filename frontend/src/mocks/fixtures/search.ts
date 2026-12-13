import type { Schema } from '@/api/types'

import { FILES, SYMBOLS, fileById, symbolRef } from './base'
import { symbolSummary } from './source'

/** Deterministic fixture search over the fixture files: substring match per line. */
export function searchResults(
  q: string,
  mode: Schema<'SearchMode'>,
  page: number,
  pageSize: number,
): Schema<'SearchPage'> {
  const needle = q.toLowerCase()
  const hits: Schema<'SearchResult'>[] = []
  if (mode === 'symbol') {
    for (const s of SYMBOLS.filter((x) => x.qualifiedName.toLowerCase().includes(needle))) {
      hits.push({
        kind: 'symbol',
        path: fileById(s.fileId).path,
        language: fileById(s.fileId).language,
        start_line: s.start,
        end_line: s.end,
        snippet: s.signature,
        snippet_start_line: s.start,
        highlights: [],
        symbol: symbolRef(s),
        score: s.name.toLowerCase() === needle ? 1 : 0.6,
        signals: {
          keyword: null,
          keyword_rank: null,
          semantic: null,
          semantic_rank: null,
          symbol: s.name.toLowerCase() === needle ? 1 : 0.6,
          symbol_rank: hits.length + 1,
          rrf: null,
          graph: null,
          graph_parent: null,
          pagerank: symbolSummary(s).pagerank,
        },
      })
    }
  } else {
    for (const f of FILES) {
      const lines = f.text?.split('\n') ?? []
      lines.forEach((line, i) => {
        const col = line.toLowerCase().indexOf(needle)
        if (col === -1) return
        const rank = hits.length + 1
        const semantic = mode === 'keyword' ? null : Number((0.82 - rank * 0.03).toFixed(3))
        const rrf = mode.startsWith('hybrid') ? Number((2 / (60 + rank)).toFixed(5)) : null
        hits.push({
          kind: 'chunk',
          path: f.path,
          language: f.language,
          start_line: i + 1,
          end_line: Math.min(lines.length, i + 3),
          snippet: lines.slice(i, i + 3).join('\n'),
          snippet_start_line: i + 1,
          highlights: [{ line: i + 1, start_col: col, end_col: col + q.length }],
          symbol: null,
          score: rrf ?? semantic ?? Number((-8.5 + rank * 0.4).toFixed(2)),
          signals: {
            keyword: mode === 'semantic' ? null : Number((-8.5 + rank * 0.4).toFixed(2)),
            keyword_rank: mode === 'semantic' ? null : rank,
            semantic,
            semantic_rank: semantic === null ? null : rank,
            symbol: null,
            symbol_rank: null,
            rrf,
            graph: mode === 'hybrid_graph' && rank > 5 ? 0.5 : null,
            graph_parent: mode === 'hybrid_graph' && rank > 5 ? 'backend/taskboard/api/routes.py' : null,
            pagerank: 0.05,
          },
        })
      })
    }
  }
  const start = (page - 1) * pageSize
  return {
    page,
    page_size: pageSize,
    total: hits.length,
    mode,
    query: q,
    items: hits.slice(start, start + pageSize),
    took_ms: 12.4,
    semantic_available: true,
    notice: null,
  }
}
