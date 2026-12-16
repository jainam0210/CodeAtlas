import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, unwrap } from '@/api/client'
import type { RepoDetail } from '@/api/types'
import { repoParams } from './common'

export const reposQuery = { queryKey: ['repos'], queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/repos', { signal })) }

export function repoQuery(id: string) {
  return {
    queryKey: ['repo', id],
    queryFn: async ({ signal }: { signal: AbortSignal }): Promise<RepoDetail> => unwrap(await api.GET('/api/repos/{repo_id}', { params: { path: repoParams(id) }, signal })),
  }
}

export function useRefresh(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/repos/{repo_id}/refresh', { params: { path: repoParams(id) } })),
    onSuccess: ({ job }) => {
      client.setQueryData(['job', job.id], job)
      void client.invalidateQueries({ queryKey: ['repo', id] })
      void client.invalidateQueries({ queryKey: ['repos'] })
    },
  })
}

export const symbolsQuery = (id: string, q = '', pageSize = 100) => ({
  queryKey: ['data', id, 'symbols', q, pageSize],
  queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/repos/{repo_id}/symbols', { params: { path: repoParams(id), query: { q: q || undefined, page_size: pageSize } }, signal })),
})

export const languageQuery = { queryKey: ['languages'], queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/languages', { signal })) }

export function fileQuery(id: string, path: string) {
  return {
    queryKey: ['data', id, 'file', path],
    queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/repos/{repo_id}/file', { params: { path: repoParams(id), query: { path } }, signal })),
  }
}

export const treeQuery = (id: string) => ({
  queryKey: ['data', id, 'tree'],
  queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/repos/{repo_id}/tree', { params: { path: repoParams(id) }, signal })),
})

export const jobQuery = (id: number) => ({
  queryKey: ['job', id],
  queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/jobs/{job_id}', { params: { path: { job_id: id } }, signal })),
})

export const providersQuery = { queryKey: ['providers'], queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/providers', { signal })) }

export const settingsQuery = { queryKey: ['settings'], queryFn: async ({ signal }: { signal: AbortSignal }) => unwrap(await api.GET('/api/settings', { signal })) }
