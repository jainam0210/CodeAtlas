import type { ProviderCatalog } from '@/api/step5-contract'
import type { Schema } from '@/api/types'

import { REPO_ID } from './base'

export const settings: Schema<'Settings'> = {
  ai: {
    provider: null,
    models: {
      gemini: { answer: 'gemini-3.5-flash-lite', fast: 'gemini-3.1-flash-lite' },
      groq: { answer: 'openai/gpt-oss-120b', fast: 'openai/gpt-oss-20b' },
      mock: { answer: 'mock-answer', fast: 'mock-fast' },
    },
    timeout_s: 60,
    max_retries: 3,
    context_token_budget: 12000,
    context_token_budgets: { groq: 5000 },
  },
  embeddings: {
    provider: 'local',
    model: 'jinaai/jina-embeddings-v2-base-code',
    fallback_model: 'BAAI/bge-small-en-v1.5',
  },
  limits: {
    max_file_size_bytes: 1048576,
    max_files: 20000,
    max_total_text_bytes: 209715200,
    clone_max_pack_bytes: 1073741824,
  },
  imports: { host_allowlist: ['github.com', 'gitlab.com', 'bitbucket.org'] },
  git: { max_commits: 5000 },
  search: { default_mode: 'hybrid_graph', exclude_secrets_from_search: false },
  architecture: { group_depth: 2 },
}

/** Shallow-merge each section of a partial update (mirrors the backend semantics). */
export function applySettingsUpdate(
  current: Schema<'Settings'>,
  update: Schema<'SettingsUpdate'>,
): Schema<'Settings'> {
  const pick = <T extends object>(base: T, patch: object | null | undefined): T => {
    if (!patch) return base
    const defined = Object.fromEntries(Object.entries(patch).filter(([, v]) => v != null))
    return { ...base, ...defined }
  }
  const { disable_provider, provider, models, context_token_budgets, ...ai } = update.ai ?? {}
  return {
    ai: {
      ...pick(current.ai, ai),
      provider: disable_provider ? null : provider ?? current.ai.provider,
      models: pick(current.ai.models, models),
      context_token_budgets: pick(current.ai.context_token_budgets, context_token_budgets),
    },
    embeddings: pick(current.embeddings, update.embeddings),
    limits: pick(current.limits, update.limits),
    imports: pick(current.imports, update.imports),
    git: pick(current.git, update.git),
    search: pick(current.search, update.search),
    architecture: pick(current.architecture, update.architecture),
  }
}

// TODO-contract B7: catalog entries are independent of the saved model IDs.
export const providers: ProviderCatalog = {
  providers: [
    {
      name: 'gemini',
      configured: true,
      key_source: 'env',
      models: ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite'],
      default_model: 'gemini-3.5-flash-lite',
      supports_embeddings: true,
      supports_structured_output: true,
      available_models: [
        { id: 'gemini-3.5-flash-lite', free_tier: true, available: true, context_token_budget: 12000 },
        { id: 'gemini-3.5-flash', free_tier: true, available: true, context_token_budget: 12000 },
        { id: 'gemini-3.1-flash-lite', free_tier: true, available: true, context_token_budget: 12000 },
        { id: 'gemma-4-31b-it', free_tier: true, available: true, context_token_budget: 12000 },
      ],
      models_source: 'live',
      models_error: null,
      data_notice: 'Selected code excerpts and your question are sent to Google. Requests made with a free-tier Gemini API key may be used by Google to improve its products, so do not use a free-tier key for code you may not share.',
    },
    {
      name: 'groq',
      configured: false,
      key_source: null,
      models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b'],
      default_model: 'openai/gpt-oss-120b',
      supports_embeddings: false,
      supports_structured_output: false,
      available_models: [
        { id: 'openai/gpt-oss-120b', free_tier: true, available: null, context_token_budget: 5000 },
        { id: 'openai/gpt-oss-20b', free_tier: true, available: null, context_token_budget: 5000 },
        { id: 'qwen/qwen3.8-27b', free_tier: true, available: null, context_token_budget: 5000 },
      ],
      models_source: 'static',
      models_error: null,
      data_notice: 'Selected code excerpts and your question are sent to Groq and handled under Groq\'s own terms.',
    },
    {
      name: 'mock',
      configured: true,
      key_source: null,
      models: ['mock-answer', 'mock-fast'],
      default_model: 'mock-answer',
      supports_embeddings: true,
      supports_structured_output: true,
      available_models: [
        { id: 'mock-answer', free_tier: false, available: null, context_token_budget: 12000 },
        { id: 'mock-fast', free_tier: false, available: null, context_token_budget: 12000 },
      ],
      models_source: 'static',
      models_error: null,
      data_notice: 'The mock provider runs inside CodeAtlas; nothing leaves this machine.',
    },
  ],
  embeddings: [
    {
      name: 'local',
      available: true,
      models: ['jinaai/jina-embeddings-v2-base-code', 'BAAI/bge-small-en-v1.5'],
      external: false,
    },
    { name: 'gemini', available: true, models: ['gemini-embedding-2'], external: true },
  ],
  active_provider: null,
}

type Support = Schema<'FeatureSupport'>

function features(
  symbols: Support,
  imports: Support,
  calls: Support,
  inheritance: Support,
  endpoints: Support,
  tests: Support,
): Schema<'LanguageFeatures'> {
  return {
    symbols,
    imports,
    calls,
    inheritance,
    endpoints,
    tests_mapping: tests,
    chunking: 'full',
    keyword_search: 'full',
    semantic_search: 'full',
  }
}

export const languages: Schema<'LanguagesResponse'> = {
  languages: [
    { language: 'python', tier: 'deep', extensions: ['.py', '.pyi'], filenames: [], features: features('full', 'full', 'full', 'full', 'full', 'full'), notes: ['Dynamic calls (getattr, importlib, eval) are reported as unresolved.'] },
    { language: 'typescript', tier: 'deep', extensions: ['.ts', '.tsx', '.mts', '.cts'], filenames: [], features: features('full', 'full', 'full', 'full', 'partial', 'full'), notes: ['tsconfig paths and package.json workspaces are resolved.'] },
    { language: 'javascript', tier: 'deep', extensions: ['.js', '.jsx', '.mjs', '.cjs'], filenames: [], features: features('full', 'full', 'full', 'full', 'partial', 'full'), notes: [] },
    { language: 'go', tier: 'standard', extensions: ['.go'], filenames: [], features: features('full', 'full', 'partial', 'none', 'partial', 'partial'), notes: ['Method calls on values are inferred by name.'] },
    { language: 'java', tier: 'standard', extensions: ['.java'], filenames: [], features: features('full', 'full', 'partial', 'full', 'partial', 'partial'), notes: [] },
    { language: 'kotlin', tier: 'standard', extensions: ['.kt', '.kts'], filenames: [], features: features('full', 'full', 'partial', 'full', 'none', 'partial'), notes: [] },
    { language: 'rust', tier: 'standard', extensions: ['.rs'], filenames: [], features: features('full', 'full', 'partial', 'partial', 'none', 'none'), notes: ['Cargo.toml is parsed as data only; no cargo or rust-analyzer.'] },
    { language: 'c', tier: 'standard', extensions: ['.c', '.h'], filenames: [], features: features('full', 'full', 'partial', 'none', 'none', 'none'), notes: [] },
    { language: 'cpp', tier: 'standard', extensions: ['.cc', '.cpp', '.cxx', '.hpp', '.hh'], filenames: [], features: features('full', 'full', 'partial', 'partial', 'none', 'none'), notes: [] },
    { language: 'markdown', tier: 'basic', extensions: ['.md'], filenames: [], features: features('none', 'none', 'none', 'none', 'none', 'none'), notes: ['Browsable and searchable; no symbols.'] },
    { language: 'dockerfile', tier: 'basic', extensions: [], filenames: ['Dockerfile'], features: features('none', 'none', 'none', 'none', 'none', 'none'), notes: ['CMD/ENTRYPOINT shown as entry-point text only.'] },
  ],
}

export function usage(repoId: string | null): Schema<'UsageResponse'> {
  const totals = {
    requests: 14,
    cached_requests: 5,
    failed_requests: 1,
    input_tokens: 41230,
    output_tokens: 3922,
    avg_latency_ms: 1870.5,
  }
  return {
    since: null,
    totals,
    by_repo: [{ ...totals, repo_id: repoId ?? REPO_ID, repo_name: 'taskboard' }],
    by_provider: [{ ...totals, provider: 'gemini', model: 'gemini-3.5-flash-lite' }],
    by_day: [
      { requests: 9, cached_requests: 3, failed_requests: 1, input_tokens: 27400, output_tokens: 2511, avg_latency_ms: 1912.1, day: '2026-12-12', provider: 'gemini' },
      { requests: 5, cached_requests: 2, failed_requests: 0, input_tokens: 13830, output_tokens: 1411, avg_latency_ms: 1795.6, day: '2026-12-13', provider: 'gemini' },
    ],
  }
}
