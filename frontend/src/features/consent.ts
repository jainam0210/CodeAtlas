import { skipToken, useQuery } from '@tanstack/react-query'

import type { RepoWithConsent } from '@/api/step5-contract'
import type { Schema } from '@/api/types'
import { settingsQuery } from './queries'

type Provider = Schema<'ProviderName'>

export const consentReceiptKey = (id?: string) => ['consent-receipt', id] as const

export function useRepoAi(repo?: RepoWithConsent) {
  const config = useQuery({ ...settingsQuery, enabled: !!repo })
  const provider = config.isError ? null : config.data?.ai.provider
  const model = provider ? config.data?.ai.models[provider].answer : undefined
  const receipt = useQuery<Provider | null>({ queryKey: consentReceiptKey(repo?.id), queryFn: skipToken })
  const status = repo?.active_ai_consent
  // Older servers only expose a global boolean. Only a grant acknowledged for
  // this provider in this session can establish its scope on those servers.
  const granted = !!provider && (status
    ? status.provider === provider && status.granted
    : repo?.ai_consent === true && receipt.data === provider)
  return { provider, model, granted, checking: config.isPending || (!!provider && !!status && status.provider !== provider), error: config.error }
}

export type RepoAi = ReturnType<typeof useRepoAi>
