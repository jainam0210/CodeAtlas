import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HttpResponse, http } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import App from '@/App'
import type { Schema } from '@/api/types'
import { overviewResponse, architectureResponse } from '@/mocks/fixtures/insights'
import { providers } from '@/mocks/fixtures/meta'
import { LOCAL_REPO_ID, REPO_ID } from '@/mocks/fixtures/base'
import { server } from '@/mocks/node'

const api = 'http://127.0.0.1:8765/api'
const workspace = '#/repos/' + REPO_ID

function renderApp(route = '#/') {
  window.history.replaceState(null, '', '/' + route)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><App /></QueryClientProvider>)
}

async function configureAi(provider: Schema<'ProviderName'>) {
  const send = (path: string, method: string, body: unknown) => fetch(api + path, {
    method, body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' },
  })
  expect((await send('/settings', 'PUT', { ai: { provider } })).ok).toBe(true)
  expect((await send('/repos/' + REPO_ID + '/consent', 'POST', { provider, granted: true })).ok).toBe(true)
}

function problem(status: number, detail: string) {
  return HttpResponse.json({ type: 'about:blank', title: 'Request failed', status, detail, instance: null },
    { status, headers: { 'Content-Type': 'application/problem+json' } })
}

function section(name: string) {
  return within(screen.getByRole('heading', { name }).closest('section')!)
}

describe('Step 5 repository and overview', () => {
  it('F1 confirms removal, handles a conflict, then removes only the selected repository', async () => {
    const user = userEvent.setup()
    const deleted = vi.fn<(url: string) => void>()
    server.use(http.delete(`*/api/repos/${LOCAL_REPO_ID}`, ({ request }) => {
      deleted(new URL(request.url).pathname)
      if (deleted.mock.calls.length === 1) return problem(409, 'An indexing job is running for this repository.')
    }))
    renderApp()
    const repos = within(screen.getByRole('region', { name: 'Your repositories' }))
    const remove = await repos.findByRole('button', { name: 'Remove notes-cli' })
    await user.click(remove)
    let confirm = screen.getByRole('alertdialog', { name: 'Remove notes-cli?' })
    expect(confirm).toHaveTextContent('Your local source stays in place.')
    await user.click(within(confirm).getByRole('button', { name: 'Cancel' }))
    expect(deleted).not.toHaveBeenCalled()

    await user.click(remove)
    confirm = screen.getByRole('alertdialog', { name: 'Remove notes-cli?' })
    const commit = within(confirm).getByRole('button', { name: 'Remove repository' })
    await user.click(commit)
    expect(await within(confirm).findByRole('alert')).toHaveTextContent('An indexing job is running')
    await user.click(commit)
    await waitFor(() => expect(repos.queryByRole('link', { name: 'notes-cli' })).not.toBeInTheDocument())
    expect(deleted.mock.calls).toEqual([['/api/repos/' + LOCAL_REPO_ID], ['/api/repos/' + LOCAL_REPO_ID]])
    expect(repos.getByRole('link', { name: 'taskboard' })).toBeVisible()
  })

  it('F2 collapses a long endpoint list and keeps its count and filter', async () => {
    const overview = overviewResponse(false)
    const endpoint = overview.extracted.endpoints[0]!
    overview.extracted.endpoints = Array.from({ length: 12 }, (_, index) => ({
      ...endpoint, id: index + 1, method: index === 11 ? 'POST' : 'GET', path: '/items/' + (index + 1),
    }))
    server.use(http.get('*/api/repos/:id/overview', () => HttpResponse.json(overview)))
    const user = userEvent.setup()
    renderApp(workspace + '/overview')
    await screen.findByRole('heading', { name: 'Endpoints (12)' })
    const endpoints = section('Endpoints (12)')
    const toggle = endpoints.getByRole('button', { name: 'Show endpoints' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(endpoints.queryByRole('textbox', { name: 'Filter endpoints' })).not.toBeInTheDocument()
    await user.click(toggle)
    const filter = endpoints.getByRole('textbox', { name: 'Filter endpoints' })
    await user.type(filter, 'post /items')
    expect(endpoints.getByText('1 of 12 endpoints')).toBeVisible()
    expect(endpoints.getByText('POST /items/12')).toBeVisible()
    expect(endpoints.queryByText('GET /items/1')).not.toBeInTheDocument()
    await user.click(toggle)
    await user.click(toggle)
    expect(filter).toHaveValue('post /items')
    await user.type(filter, 'x')
    expect(endpoints.getByText('No endpoints match this filter.')).toBeVisible()
  })

  it('F3 places the labelled AI interpretation above extracted facts', async () => {
    await configureAi('mock')
    renderApp(workspace + '/overview')
    const interpretation = await screen.findByRole('heading', { name: 'AI interpretation' })
    const extracted = await screen.findByRole('heading', { name: 'Extracted from the repository' })
    expect(interpretation.compareDocumentPosition(extracted) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(section('AI interpretation').getByRole('button', { name: 'Generate' })).toBeEnabled()
  })
})

describe('Step 5 provider UX', () => {
  it('F5 refetches provider-scoped consent on a switch and leaves consent on the original provider intact', async () => {
    await configureAi('gemini')
    const user = userEvent.setup()
    renderApp(workspace + '/settings')
    const consent = await screen.findByRole('switch', { name: 'AI consent' })
    await waitFor(() => expect(consent).toBeChecked())
    const provider = await screen.findByRole('combobox', { name: 'Active provider' })
    const save = screen.getByRole('button', { name: 'Save settings' })

    await user.selectOptions(provider, 'groq')
    expect(consent).toBeChecked()
    await user.click(save)
    await waitFor(() => { expect(consent).not.toBeChecked(); expect(consent).toBeEnabled() })
    await user.click(consent)
    const dialog = screen.getByRole('dialog', { name: 'Allow AI for taskboard?' })
    expect(within(dialog).getByText('groq')).toBeVisible()
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))

    const nav = within(screen.getByRole('navigation', { name: 'Repository pages' }))
    await user.click(nav.getByRole('link', { name: 'Ask' }))
    const question = await screen.findByRole('textbox', { name: 'Question' })
    await user.type(question, 'What does the API do?')
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()

    await user.click(nav.getByRole('link', { name: 'Settings' }))
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Active provider' }), 'gemini')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    await waitFor(() => expect(screen.getByRole('switch', { name: 'AI consent' })).toBeChecked())
    await user.click(nav.getByRole('link', { name: 'Ask' }))
    expect(await screen.findByRole('button', { name: 'Send' })).toBeEnabled()
  })

  it('F6 lists free-tier options first and persists dropdown and custom selections', async () => {
    const model = (id: string, free_tier: boolean): Schema<'ProviderInfo'>['available_models'][number] => ({ id, free_tier, available: null, context_token_budget: 12000 })
    const catalog = providers.providers.map((provider) => ({
      ...provider, available_models: provider.name === 'mock'
        ? [model('mock-paid', false), model('mock-fast', true), model('mock-answer', true)] : [],
    }))
    server.use(http.get('*/api/providers', () => HttpResponse.json({ ...providers, providers: catalog })))
    const user = userEvent.setup()
    renderApp('#/settings')
    const provider = await screen.findByRole('combobox', { name: 'Active provider' })
    await user.selectOptions(provider, 'gemini')
    expect(screen.getByRole('textbox', { name: 'Answer model' })).toHaveValue('gemini-3.5-flash-lite')
    await user.selectOptions(provider, 'mock')
    const answer = screen.getByRole('combobox', { name: 'Answer model' })
    expect(within(answer).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'mock-fast · Free tier', 'mock-answer · Free tier', 'mock-paid', 'Custom model…',
    ])
    await user.selectOptions(answer, 'mock-fast')
    expect(screen.queryByRole('combobox', { name: 'Fast model' })).not.toBeInTheDocument()
    await user.selectOptions(answer, '')
    await user.type(screen.getByRole('textbox', { name: 'Custom answer model' }), 'mock-answer-variant')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    await screen.findByText('Settings saved')
    expect(await (await fetch(api + '/settings')).json()).toMatchObject({
      ai: { provider: 'mock', models: { mock: { answer: 'mock-answer-variant', fast: 'mock-fast' } } },
    })
  })

  it('F7 shows the outage banner for network and gateway failures and clears it when reconnected', async () => {
    let failure: 'network' | 'gateway' | undefined = 'network'
    server.use(http.get('*/api/repos', () => failure === 'network' ? HttpResponse.error() :
      failure === 'gateway' ? HttpResponse.text('Bad Gateway', { status: 502 }) : undefined))
    const user = userEvent.setup()
    renderApp()
    const retry = await screen.findByRole('button', { name: 'Retry connection' })
    const banner = retry.closest('[role="alert"]')!
    expect(banner).toHaveTextContent('Server unreachable')

    failure = 'gateway'
    await user.click(retry)
    await waitFor(() => expect(retry).toBeEnabled())
    expect(banner).toBeVisible()

    failure = undefined
    await user.click(retry)
    const repos = within(screen.getByRole('region', { name: 'Your repositories' }))
    expect(await repos.findByRole('link', { name: 'taskboard' })).toBeVisible()
    expect(banner).not.toBeInTheDocument()
  })

  it('F8 shows provider details from an Ask stream error', async () => {
    await configureAi('mock')
    const detail = 'Groq rejected this request because the context is too large. Narrow the question or switch models in Settings.'
    server.use(http.post('*/api/repos/:id/ask', () => new HttpResponse(
      'event: error\ndata: ' + JSON.stringify({ type: 'error', problem: { status: 413, detail } }) + '\n\n',
      { headers: { 'Content-Type': 'text/event-stream' } },
    )))
    const user = userEvent.setup()
    renderApp(workspace + '/ask')
    await user.type(await screen.findByRole('textbox', { name: 'Question' }), 'What does the API do?')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    expect(await within(screen.getByRole('article')).findByRole('alert')).toHaveTextContent(detail)
    expect(screen.queryByText('Server unreachable')).not.toBeInTheDocument()
  })

  it.each([
    ['overview', 'Extracted from the repository', 'Gemini rejected the selected model. Choose a supported model in Settings.'],
    ['architecture', 'Layer observations', 'The Gemini free-tier quota is exhausted. Try again later or switch providers in Settings.'],
  ] as const)('F8 displays the %s provider error alongside deterministic data', async (kind, heading, detail) => {
    await configureAi('mock')
    server.use(http.get('*/api/repos/:id/' + kind, ({ request }) => {
      if (new URL(request.url).searchParams.get('ai') !== 'true') return
      if (kind === 'overview') return problem(502, detail)
      return HttpResponse.json({ ...architectureResponse(false), ai_status: 'quota_exhausted', ai_error: detail })
    }))
    const user = userEvent.setup()
    renderApp(workspace + '/' + kind)
    expect(await screen.findByRole('heading', { name: heading })).toBeVisible()
    const interpretation = section('AI interpretation')
    await user.click(interpretation.getByRole('button', { name: 'Generate' }))
    expect(await interpretation.findByRole('alert')).toHaveTextContent(detail)
    expect(screen.getByRole('heading', { name: heading })).toBeVisible()
    expect(screen.queryByText('Server unreachable')).not.toBeInTheDocument()
  })

  it('F8 preserves a provider error when saving Settings', async () => {
    const detail = 'This provider project has no billing credits. Use a free-tier key or switch providers.'
    server.use(http.put('*/api/settings', () => problem(402, detail)))
    const user = userEvent.setup()
    renderApp('#/settings')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Active provider' }), 'gemini')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await within(screen.getByRole('main')).findByRole('alert')).toHaveTextContent(detail)
  })
})

it('keeps a submitted local search in keyword mode after the repository default changes', async () => {
  const user = userEvent.setup()
  const seeded = await fetch(api + '/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ search: { default_mode: 'keyword' } }),
  })
  expect(seeded.ok).toBe(true)
  const modes: (string | null)[] = []
  const observe = ({ request }: { request: Request }) => {
    const url = new URL(request.url)
    if (url.pathname.endsWith('/search') && url.searchParams.get('q') === 'private query terms') {
      modes.push(url.searchParams.get('mode'))
    }
  }
  server.events.on('request:start', observe)
  try {
    renderApp(workspace + '/search')
    await user.type(await screen.findByRole('textbox', { name: 'Search repository' }), 'private query terms')
    await user.click(screen.getByRole('button', { name: 'Search' }))
    await waitFor(() => expect(modes).toEqual(['keyword']))
    await user.click(screen.getByRole('link', { name: 'Settings' }))
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Default search mode' }), 'hybrid')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    await screen.findByText('Settings saved')
    await user.click(within(screen.getByRole('navigation', { name: 'Repository pages' })).getByRole('link', { name: 'Search' }))
    await screen.findByRole('button', { name: 'Hybrid', pressed: true })
    expect(modes.every((mode) => mode === 'keyword')).toBe(true)
    const input = screen.getByRole('textbox', { name: 'Search repository' })
    await user.clear(input)
    await user.type(input, 'private query terms')
    await user.click(screen.getByRole('button', { name: 'Search' }))
    await waitFor(() => expect(modes.at(-1)).toBe('hybrid'))
  } finally {
    server.events.removeListener('request:start', observe)
  }
})

it('shows history and coverage reasons while those capabilities remain available', async () => {
  const user = userEvent.setup()
  const response = await fetch(api + '/repos/' + REPO_ID)
  const repo = await response.json() as Schema<'RepoDetail'>
  server.use(http.get('*/api/repos/' + REPO_ID, () => HttpResponse.json({
    ...repo,
    capabilities: {
      ...repo.capabilities,
      git: true,
      git_reason: 'Stored history is older than the source index.',
      semantic_search: true,
      semantic_reason: 'Semantic search covers part of this repository.',
    },
  })))
  renderApp(workspace + '/git')
  expect(await screen.findByText('Stored history is older than the source index.')).toBeVisible()
  await user.click(within(screen.getByRole('navigation', { name: 'Repository pages' })).getByRole('link', { name: 'Search' }))
  await user.click(await screen.findByRole('button', { name: 'Semantic' }))
  expect(await screen.findByText('Semantic search covers part of this repository.')).toBeVisible()
})
