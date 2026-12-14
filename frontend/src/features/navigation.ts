import { BookOpen, Braces, CircleHelp, Download, GitBranch, GitCommitHorizontal, Layers3, LayoutDashboard, Network, Search, Settings2, Sparkles, Workflow } from 'lucide-react'
import type { Schema } from '@/api/types'
import type { SourceLocation } from './common'

export const pages = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, shortcut: 'o' },
  { id: 'source', label: 'Source', icon: Braces, shortcut: 's' },
  { id: 'dependencies', label: 'Dependencies', icon: Network, shortcut: 'd' },
  { id: 'calls', label: 'Call graph', icon: Workflow, shortcut: 'c' },
  { id: 'architecture', label: 'Architecture', icon: Layers3, shortcut: 'a' },
  { id: 'search', label: 'Search', icon: Search, shortcut: 'f' },
  { id: 'ask', label: 'Ask', icon: Sparkles, shortcut: 'q' },
  { id: 'impact', label: 'Impact', icon: GitBranch, shortcut: 'i' },
  { id: 'git', label: 'Git insights', icon: GitCommitHorizontal, shortcut: 'g' },
  { id: 'learn', label: 'Learn', icon: BookOpen, shortcut: 'l' },
  { id: 'interview', label: 'Interview', icon: CircleHelp, shortcut: 'n' },
  { id: 'export', label: 'Export', icon: Download, shortcut: 'e' },
  { id: 'settings', label: 'Settings', icon: Settings2, shortcut: ',' },
] as const

export type Page = typeof pages[number]['id']
export type Route = { repo?: string; page?: Page; source?: SourceLocation; target?: string; stage?: string }

export function readRoute(): Route {
  const [pathname, search] = window.location.hash.slice(1).split('?')
  const [, , repo, page] = pathname?.split('/') ?? []
  if (pathname === '/settings') return { page: 'settings' }
  if (!repo) return {}
  const found = pages.find((item) => item.id === page)
  const params = new URLSearchParams(search)
  const path = params.get('path')
  const start = Number(params.get('line')) || undefined
  const end = Number(params.get('end')) || undefined
  return {
    repo,
    page: found?.id ?? 'overview',
    source: path ? { path, start, end } : undefined,
    target: params.get('target') ?? undefined,
    stage: params.get('stage') ?? undefined,
  }
}

export function href(route: Route) {
  if (!route.repo) return route.page === 'settings' ? '#/settings' : '#/'
  const query = new URLSearchParams()
  if (route.source) {
    query.set('path', route.source.path)
    if (route.source.start) query.set('line', String(route.source.start))
    if (route.source.end) query.set('end', String(route.source.end))
  }
  if (route.target) query.set('target', route.target)
  if (route.stage) query.set('stage', route.stage)
  const suffix = query.size ? '?' + query : ''
  return '#/repos/' + encodeURIComponent(route.repo) + '/' + (route.page ?? 'overview') + suffix
}

export function flattenTree(nodes: Schema<'TreeNode'>[]): Schema<'TreeNode'>[] {
  return nodes.flatMap((node) => node.kind === 'dir' ? flattenTree(node.children ?? []) : [node])
}
