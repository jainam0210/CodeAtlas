export type SourceLocation = { path: string; start?: number; end?: number }
export type OpenSource = (location: SourceLocation) => void
export type InspectSymbol = (id: number) => void

export const repoParams = (id: string) => ({ repo_id: id })
export const formatNumber = (number: number) => number.toLocaleString()
export const words = (value: string) => value.replaceAll('_', ' ')
const providerNames: Record<string, string> = { gemini: 'Gemini', groq: 'Groq', mock: 'Mock' }
export const providerName = (name: string) => providerNames[name] ?? name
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

/** The definition API takes zero-based Unicode code-point columns. */
export function sourceColumn(line: string, utf16Offset: number): number {
  return Array.from(line.slice(0, utf16Offset)).length
}
