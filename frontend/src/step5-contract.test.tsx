/** Step 5 backend contract in the UI: notices, consent status, budgets, provider answers,
 *  the embedding phase, and source navigation from text-only views. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import App from '@/App'
import type { Schema } from '@/api/types'
import { REPO_ID } from '@/mocks/fixtures/base'
import { overviewResponse } from '@/mocks/fixtures/insights'
import { providers } from '@/mocks/fixtures/meta'
import { makeJob, repoDetail } from '@/mocks/fixtures/repos'
import { server } from '@/mocks/node'

const api = 'http://127.0.0.1:8765/api'

function renderApp(page: string) {
  window.history.replaceState(null, '', page ? `/#/repos/${REPO_ID}/${page}` : '/#/settings')
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><App /></QueryClientProvider>)
}

async function send(path: string, method: string, body: unknown) {
  const response = await fetch(api + path, { method, body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } })
  expect(response.ok).toBe(true)
}

const section = (name: string) => within(screen.getByRole('heading', { name }).closest('section')!)
const legendText = 'one definition found through scopes and imports'

describe('consent', () => {
  it.each(['gemini', 'groq'] as const)('shows the %s data notice before consent can be given', async (name) => {
    await send('/settings', 'PUT', { ai: { provider: name } })
    const user = userEvent.setup()
    renderApp('settings')
    const toggle = await screen.findByRole('switch', { name: 'AI consent' })
    await waitFor(() => expect(toggle).toBeEnabled())
    await user.click(toggle)
    const dialog = within(screen.getByRole('dialog', { name: 'Allow AI for taskboard?' }))
    const info = providers.providers.find((item) => item.name === name)!
    expect(await dialog.findByText(info.data_notice)).toBeVisible()
    expect(dialog.queryAllByText(/used by Google to improve its products/)).toHaveLength(name === 'gemini' ? 1 : 0)
    await user.click(dialog.getByRole('button', { name: 'Allow selected excerpts' }))
    await waitFor(() => expect(toggle).toBeChecked())
  })

  it('cannot be given while the notice is unavailable', async () => {
    await send('/settings', 'PUT', { ai: { provider: 'gemini' } })
    server.use(http.get('*/api/providers', () => HttpResponse.json(
      { type: 'about:blank', title: 'Error', status: 500, detail: 'Provider list failed.', instance: null }, { status: 500 })))
    const user = userEvent.setup()
    renderApp('settings')
    const toggle = await screen.findByRole('switch', { name: 'AI consent' })
    await waitFor(() => expect(toggle).toBeEnabled())
    await user.click(toggle)
    const dialog = within(screen.getByRole('dialog', { name: 'Allow AI for taskboard?' }))
    expect(await dialog.findByRole('alert')).toHaveTextContent('Provider list failed.')
    expect(dialog.getByRole('button', { name: 'Allow selected excerpts' })).toBeDisabled()
  })

  it('says why consent is needed again after a provider switch', async () => {
    await send('/settings', 'PUT', { ai: { provider: 'gemini' } })
    await send(`/repos/${REPO_ID}/consent`, 'POST', { provider: 'gemini', granted: true })
    await send('/settings', 'PUT', { ai: { provider: 'groq' } })
    renderApp('settings')
    expect(await screen.findByText('Consent was given for another provider. Grant consent for groq first.')).toBeVisible()
    expect(screen.getByRole('switch', { name: 'AI consent' })).not.toBeChecked()
  })
})

describe('provider settings', () => {
  it('edits the context limit and explains where the model list comes from', async () => {
    const error = 'Groq rejected the API key (401).'
    server.use(http.get('*/api/providers', () => HttpResponse.json({ ...providers, providers: providers.providers.map((item) => item.name !== 'groq' ? item : {
      ...item, models_error: error,
      available_models: item.available_models.map((model) => model.id === 'openai/gpt-oss-20b' ? { ...model, available: false } : model),
    }) })))
    const user = userEvent.setup()
    renderApp('')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Active provider' }), 'groq')
    expect(screen.getByText(/Built-in model list, not checked against the provider\./)).toHaveTextContent(error)
    expect(within(screen.getByRole('combobox', { name: 'Answer model' })).getByRole('option', { name: /gpt-oss-20b/ })).toHaveTextContent('Not offered for this key')
    expect(screen.getByText(/estimated input budget for openai\/gpt-oss-120b is 5,000 tokens/)).toBeVisible()
    const limit = screen.getByRole('spinbutton', { name: 'Context limit (tokens)' })
    expect(limit).toHaveValue(5000)
    await user.clear(limit)
    await user.type(limit, '3000')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    await screen.findByText('Settings saved')
    const saved = await (await fetch(api + '/settings')).json() as Schema<'Settings'>
    expect(saved.ai.context_token_budgets).toEqual({ groq: 3000 })
  })

  it('separates advice from the provider’s own words', async () => {
    await send('/settings', 'PUT', { ai: { provider: 'mock' } })
    await send(`/repos/${REPO_ID}/consent`, 'POST', { provider: 'mock', granted: true })
    const said = 'Request too large: Limit 8000, Requested 13011'
    const problem = {
      type: 'https://codeatlas.local/problems/ai-request-too-large', title: 'Error', status: 413, instance: null,
      detail: `Ask a narrower question. Groq said: "${said}"`,
      provider: 'groq', provider_status: 413, provider_message: said,
    }
    server.use(http.post('*/api/repos/:id/ask', () => new HttpResponse(
      `event: error\ndata: ${JSON.stringify({ type: 'error', problem })}\n\n`, { headers: { 'Content-Type': 'text/event-stream' } })))
    const user = userEvent.setup()
    renderApp('ask')
    await user.type(await screen.findByRole('textbox', { name: 'Question' }), 'Why?')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    const alert = await within(screen.getByRole('article')).findByRole('alert')
    expect(alert).toHaveTextContent(/^Ask a narrower question\.\s*Groq · HTTP 413 · Request too large: Limit 8000, Requested 13011$/)
  })
})

describe('embedding phase', () => {
  it('says on every page that semantic search is still indexing, then refreshes when it ends', async () => {
    let finished = false
    const reason = 'Embeddings are still being computed.'
    server.use(
      http.get('*/api/repos/:id', () => HttpResponse.json({
        ...repoDetail, active_job_id: finished ? null : 99,
        capabilities: { ...repoDetail.capabilities, semantic_search: finished, semantic_reason: finished ? null : reason },
      } satisfies Schema<'RepoDetail'>)),
      http.get('*/api/jobs/99', () => HttpResponse.json(makeJob(99, REPO_ID, finished
        ? { status: 'succeeded', phase: null } : { phase: 'embed', progress: { phase: 'embed', done: 12, total: 1340 } }))),
      // The stream stays silent: pages without a progress panel must not depend on it.
      http.get('*/api/jobs/99/events', () => new HttpResponse(new ReadableStream(), { headers: { 'Content-Type': 'text/event-stream' } })),
    )
    const user = userEvent.setup()
    renderApp('overview')
    expect((await screen.findAllByText('Semantic search is still indexing'))[0]).toBeVisible()
    expect(screen.getByText('Semantic search indexing · 12 of 1,340 chunks')).toBeVisible()
    // Structural facts are usable meanwhile.
    expect(await screen.findByRole('heading', { name: 'Extracted from the repository' })).toBeVisible()
    const nav = within(screen.getByRole('navigation', { name: 'Repository pages' }))
    await user.click(nav.getByRole('link', { name: 'Search' }))
    expect(await screen.findByText(/Keyword and symbol search are ready/)).toBeVisible()
    await user.click(nav.getByRole('link', { name: 'Ask' }))
    expect(await screen.findByText(/excerpts for an answer come from keyword, symbol and graph matches/)).toBeVisible()
    finished = true
    await waitFor(() => expect(screen.queryByText(/Semantic search (is still )?indexing/)).not.toBeInTheDocument())
  })
})

describe('source navigation in text views', () => {
  it('links cycle members and the files of test directories', async () => {
    const body = overviewResponse(false)
    body.extracted.cycles = [{ size: 2, members: ['backend/taskboard/main.py', 'backend/taskboard/api/routes.py'] }]
    server.use(http.get('*/api/repos/:id/overview', () => HttpResponse.json(body)))
    const user = userEvent.setup()
    renderApp('overview')
    await screen.findByRole('heading', { name: 'Dependency cycles' })
    expect(section('Dependency cycles').getByText('2 files that depend on each other')).toBeVisible()
    const tests = section('Configuration and tests')
    await user.click(tests.getByText('backend/tests/'))
    const file = await tests.findByRole('button', { name: /^backend\/tests\/.+\.py$/ })
    await user.click(file)
    expect(window.location.hash).toContain('/source?path=backend%2Ftests%2F')
    await user.click(within(screen.getByRole('navigation', { name: 'Repository pages' })).getByRole('link', { name: 'Overview' }))
    await screen.findByRole('heading', { name: 'Dependency cycles' })
    await user.click(section('Dependency cycles').getByRole('button', { name: 'backend/taskboard/api/routes.py' }))
    expect(window.location.hash).toContain('/source?path=backend%2Ftaskboard%2Fapi%2Froutes.py')
  })

  it('opens each call-path step and explains confidence beside the path', async () => {
    const user = userEvent.setup()
    renderApp('learn')
    await user.click(await screen.findByRole('button', { name: /Key execution paths/ }))
    const paths = section('Static paths to trace')
    expect(paths.getByText(legendText)).toBeVisible()
    await user.click(paths.getByText(/^Path 1/))
    await user.click(paths.getAllByRole('button', { name: /TaskService\.create_task$/ })[0]!)
    const details = await screen.findByRole('complementary', { name: 'Symbol details' })
    expect(await within(details).findByRole('heading', { name: 'create_task' })).toBeVisible()
    expect(within(details).getByText(legendText)).toBeVisible()
    await user.click(within(details).getByRole('button', { name: /^References/ }))
    const references = await screen.findByRole('complementary', { name: 'References' })
    expect(await within(references).findByText(legendText)).toBeVisible()
  })
})
