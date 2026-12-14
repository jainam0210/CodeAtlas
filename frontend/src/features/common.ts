import { ApiError } from '@/api/client'

export type SourceLocation = { path: string; start?: number; end?: number }
export type OpenSource = (location: SourceLocation) => void
export type InspectSymbol = (id: number) => void

export const repoParams = (id: string) => ({ repo_id: id })
export const formatNumber = (number: number) => number.toLocaleString()
export const words = (value: string) => value.replaceAll('_', ' ')
export const basename = (path: string) => path.split('/').at(-1) || path

export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename.replace(/[^a-zA-Z0-9._-]/g, '-')
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const searchModes = [
  ['keyword', 'Keyword'], ['symbol', 'Symbol'], ['semantic', 'Semantic'], ['hybrid', 'Hybrid'], ['hybrid_graph', 'Hybrid + graph'],
] as const


/** The backend's detail when an endpoint is not implemented yet (HTTP 501, a later phase). */
export function notImplemented(error: Error | null): string | null {
  return error instanceof ApiError && error.problem.status === 501 ? error.problem.detail : null
}
