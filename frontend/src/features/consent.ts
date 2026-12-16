import { useQuery } from '@tanstack/react-query'

import type { RepoDetail } from '@/api/types'
import { settingsQuery } from './queries'

/**
 * Whether this repository may use AI now. Consent belongs to a repository and a provider, and
 * `ai_consent_status` describes the provider that was active when the server answered. Until it
 * names the provider in the current settings, nothing is treated as granted.
 */
export function useRepoAi(repo?: RepoDetail) {
  const config = useQuery({ ...settingsQuery, enabled: !!repo })
  const provider = config.isError ? null : config.data?.ai.provider ?? null
  const model = provider ? config.data?.ai.models[provider].answer : undefined
  const status = repo?.ai_consent_status
  const current = status?.active_provider === provider
  return {
    provider, model,
    granted: !!provider && current && !!status?.granted,
    needsReconsent: !!provider && current && !!status?.needs_reconsent,
    checking: config.isPending || (!!provider && !!status && !current),
    error: config.error,
  }
}

export type RepoAi = ReturnType<typeof useRepoAi>
