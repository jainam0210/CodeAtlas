import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

import type { Job, RepoDetail } from '@/api/types'
import { jobQuery } from './queries'

const POLL_MS = import.meta.env.MODE === 'test' ? 50 : 2_000

const isRunning = (job?: Job) => job?.status === 'running' || job?.status === 'queued'

export type SemanticIndexing = { done: number; total: number | null; partial: boolean }

/**
 * Embeddings are computed last, after the repository is already `ready`. Follows the active job
 * from any page, and refetches what it publishes: the structure when the embed phase starts,
 * and the semantic search status when the job ends.
 */
export function useSemanticIndexing(repo?: RepoDetail): SemanticIndexing | undefined {
  const client = useQueryClient()
  const jobId = repo?.active_job_id ?? null
  const id = repo?.id
  const { data: job } = useQuery({
    ...jobQuery(jobId ?? 0),
    enabled: jobId != null,
    refetchInterval: (query) => !query.state.data || isRunning(query.state.data) ? POLL_MS : false,
  })
  const embedding = job?.status === 'running' && job.phase === 'embed'
  const finished = !!job && !isRunning(job)
  useEffect(() => {
    if (!id || (!embedding && !finished)) return
    void client.invalidateQueries({ queryKey: ['repo', id] })
    void client.invalidateQueries({ queryKey: ['repos'] })
    void client.invalidateQueries({ queryKey: ['data', id] })
  }, [client, id, embedding, finished])
  if (!embedding || !repo) return undefined
  return { done: job.progress.done, total: job.progress.total || null, partial: repo.capabilities.semantic_search }
}
