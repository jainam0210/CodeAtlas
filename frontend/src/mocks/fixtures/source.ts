import type { Schema } from '@/api/types'

import {
  EDGES,
  ENDPOINTS,
  FILES,
  type FixtureFile,
  type FixtureSymbol,
  SHORT_COMMIT,
  SYMBOLS,
  fileById,
  symbolById,
  symbolRef,
} from './base'

function fileNode(f: FixtureFile): Schema<'TreeNode'> {
  return {
    name: f.path.split('/').pop() ?? f.path,
    path: f.path,
    kind: 'file',
    file_id: f.id,
    language: f.language,
    tier: f.tier,
    size: f.size,
    parse_status: f.parseStatus,
    skip_reason: f.skipReason ?? null,
    is_test: f.isTest ?? false,
    is_config: f.isConfig ?? false,
    is_generated: false,
    is_secret_like: f.isSecretLike ?? false,
    symlink_target: null,
    children: null,
  }
}

function dirNode(name: string, path: string): Schema<'TreeNode'> {
  return {
    name,
    path,
    kind: 'dir',
    file_id: null,
    language: null,
    tier: null,
    size: null,
    parse_status: null,
    skip_reason: null,
    is_test: false,
    is_config: false,
    is_generated: false,
    is_secret_like: false,
    symlink_target: null,
    children: [],
  }
}

/** Build the nested tree from the flat file list, directories first, then by name. */
export function buildTree(): Schema<'TreeNode'> {
  const root = dirNode('taskboard', '')
  for (const f of FILES) {
    const parts = f.path.split('/')
    let node = root
    parts.slice(0, -1).forEach((part, i) => {
      const path = parts.slice(0, i + 1).join('/')
      let child = node.children?.find((c) => c.path === path)
      if (!child) {
        child = dirNode(part, path)
        node.children?.push(child)
      }
      node = child
    })
    node.children?.push(fileNode(f))
  }
  root.children?.push({
    ...fileNode(FILES[0]!),
    name: 'docs-link',
    path: 'docs-link',
    kind: 'symlink',
    file_id: null,
    language: null,
    tier: null,
    size: null,
    parse_status: null,
    symlink_target: '../shared/docs',
  })
  const sort = (n: Schema<'TreeNode'>) => {
    n.children?.sort((a, b) =>
      a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === 'dir' ? -1 : 1,
    )
    n.children?.forEach(sort)
  }
  sort(root)
  return root
}

function outline(fileId: number, parentId: number | null = null): Schema<'SymbolOutline'>[] {
  return SYMBOLS.filter((s) => s.fileId === fileId && s.parentId === parentId).map((s) => ({
    id: s.id,
    name: s.name,
    qualified_name: s.qualifiedName,
    kind: s.kind,
    start_line: s.start,
    end_line: s.end,
    exported: s.exported,
    children: outline(fileId, s.id),
  }))
}

export function fileContent(f: FixtureFile): Schema<'FileContent'> {
  return {
    path: f.path,
    language: f.language,
    tier: f.tier,
    size: f.size,
    loc: f.loc,
    line_count: f.text === null ? 0 : f.text.split('\n').length,
    sha256: `${f.id.toString(16).padStart(2, '0')}`.repeat(32),
    text: f.text,
    parse_status: f.parseStatus,
    parse_error: f.skipReason ?? null,
    flags: {
      is_test: f.isTest ?? false,
      is_config: f.isConfig ?? false,
      is_generated: false,
      is_secret_like: f.isSecretLike ?? false,
    },
    outline: outline(f.id),
    commit: SHORT_COMMIT,
  }
}

export function definitionAt(path: string, line: number, col: number): Schema<'DefinitionResponse'> {
  const edge = EDGES.find(
    (e) => fileById(e.originFileId).path === path && e.line === line && e.type === 'calls',
  )
  const target = edge?.dst?.startsWith('symbol:') ? symbolById(Number(edge.dst.slice(7))) : null
  return {
    path,
    line,
    col,
    token: edge ? (edge.dstName.split('.').pop() ?? null) : null,
    candidates: target
      ? [
          {
            symbol: symbolRef(target),
            confidence: edge!.confidence,
            reason:
              edge!.confidence === 'confirmed'
                ? 'Resolved through the import of the defining module.'
                : 'Receiver type inferred from a local constructor assignment.',
          },
        ]
      : [],
    unresolved_reason:
      edge && !target ? `No definition found for \`${edge.dstName}\` in the indexed files.` : null,
  }
}

function lineText(fileId: number, line: number): string | null {
  return fileById(fileId).text?.split('\n')[line - 1]?.trim() ?? null
}

function enclosing(fileId: number, line: number): FixtureSymbol | undefined {
  return SYMBOLS.filter((s) => s.fileId === fileId && s.start <= line && line <= s.end).sort(
    (a, b) => a.end - a.start - (b.end - b.start),
  )[0]
}

export function referencesTo(symbolId: number): Schema<'Reference'>[] {
  return EDGES.filter((e) => e.dst === `symbol:${symbolId}` && e.src !== e.dst).map((e) => {
    const from = enclosing(e.originFileId, e.line)
    return {
      edge_id: e.id,
      edge_type: e.type,
      confidence: e.confidence,
      path: fileById(e.originFileId).path,
      line: e.line,
      from_symbol: from ? symbolRef(from) : null,
      excerpt: lineText(e.originFileId, e.line),
    }
  })
}

export function symbolSummary(s: FixtureSymbol, match: string | null = null): Schema<'SymbolSummary'> {
  return {
    id: s.id,
    name: s.name,
    qualified_name: s.qualifiedName,
    kind: s.kind,
    path: fileById(s.fileId).path,
    start_line: s.start,
    end_line: s.end,
    signature: s.signature,
    exported: s.exported,
    pagerank: s.pagerank,
    match,
  }
}

function related(
  edges: typeof EDGES,
  pick: (e: (typeof EDGES)[number]) => string | null,
): Schema<'RelatedSymbol'>[] {
  return edges.map((e) => {
    const id = pick(e)
    const target = id?.startsWith('symbol:') ? symbolById(Number(id.slice(7))) : undefined
    return {
      symbol: target ? symbolRef(target) : null,
      name: target?.qualifiedName ?? e.dstName,
      edge_type: e.type,
      confidence: e.confidence,
      line: e.line,
      path: fileById(e.originFileId).path,
    }
  })
}

export function symbolDetail(s: FixtureSymbol): Schema<'SymbolDetail'> {
  const node = `symbol:${s.id}`
  const parent = s.parentId === null ? undefined : symbolById(s.parentId)
  const endpoint = ENDPOINTS.find((ep) => ep.handlerId === s.id)
  return {
    ...symbolSummary(s),
    parent: parent ? symbolRef(parent) : null,
    children: SYMBOLS.filter((c) => c.parentId === s.id).map(symbolRef),
    docstring: s.docstring,
    decorators: s.decorators ?? [],
    start_col: 0,
    end_col: 0,
    language: fileById(s.fileId).language,
    callers: related(
      EDGES.filter((e) => e.type === 'calls' && e.dst === node),
      (e) => e.src,
    ),
    callees: related(
      EDGES.filter((e) => e.type === 'calls' && e.src === node),
      (e) => e.dst,
    ),
    bases: related(
      EDGES.filter((e) => e.type === 'inherits' && e.src === node),
      (e) => e.dst,
    ),
    subclasses: related(
      EDGES.filter((e) => e.type === 'inherits' && e.dst === node),
      (e) => e.src,
    ),
    references_count: referencesTo(s.id).length,
    unresolved_calls: EDGES.filter((e) => e.src === node && e.confidence === 'unresolved').length,
    endpoint: endpoint ? `${endpoint.method} ${endpoint.path}` : null,
  }
}
