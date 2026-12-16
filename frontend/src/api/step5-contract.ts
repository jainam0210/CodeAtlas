import type { RepoDetail, Schema } from './types'

// TODO-contract B7: replace this extension with the generated ProviderInfo field after merge.
export type ProviderInfo = Schema<'ProviderInfo'> & {
  available_models?: { id: string; free_tier: boolean }[]
}

export type ProviderCatalog = Omit<Schema<'ProvidersResponse'>, 'providers'> & { providers: ProviderInfo[] }

// TODO-contract B8: replace this extension with the generated RepoDetail field after merge.
export type RepoWithConsent = RepoDetail & {
  active_ai_consent?: { provider: Schema<'ProviderName'> | null; granted: boolean }
}
