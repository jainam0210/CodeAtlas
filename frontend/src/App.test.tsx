import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, HttpResponse, http } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import App from '@/App'
import { server } from '@/mocks/node'

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><App /></QueryClientProvider>)
}

beforeEach(() => {
  window.history.replaceState(null, '', '/')
})

describe('Repository dashboard', () => {
  it('lists repositories, indexing errors, and language statistics from the API', async () => {
    renderApp()
    const repoList = within(screen.getByRole('region', { name: 'Your repositories' }))
    expect(await repoList.findByRole('link', { name: 'taskboard' })).toBeInTheDocument()
    expect(repoList.getByRole('link', { name: 'notes-cli' })).toBeInTheDocument()
    expect(repoList.getByText('https://github.com/example-org/taskboard')).toBeInTheDocument()
    expect(await repoList.findByText(/11 files · 214 lines/)).toBeInTheDocument()
    expect(repoList.getByText(/permission denied/)).toBeInTheDocument()
  })

  it('shows the problem detail when the request fails', async () => {
    const user = userEvent.setup()
    server.use(http.get('*/api/repos', async () => {
      await delay(100)
      return HttpResponse.json(
        { type: 'about:blank', title: 'Unauthorized', status: 401, detail: 'Missing or invalid session.', instance: null },
        { status: 401, headers: { 'Content-Type': 'application/problem+json' } },
      )
    }))
    renderApp()
    const repositories = within(screen.getByRole('region', { name: 'Your repositories' }))
    expect(repositories.getByRole('status')).toHaveTextContent('Loading…')
    expect(await repositories.findByRole('alert')).toHaveTextContent('Missing or invalid session.')
    const notifications = within(screen.getByLabelText(/Request notifications/))
    expect(await notifications.findByText('Missing or invalid session.')).toBeVisible()
    await user.hover(notifications.getByRole('dialog'))
    await user.click(notifications.getByRole('button', { name: 'Dismiss notification' }))
    expect(repositories.getByRole('alert')).toHaveTextContent('Missing or invalid session.')
  })

  it('renders an empty state', async () => {
    server.use(http.get('*/api/repos', () => HttpResponse.json([])))
    renderApp()
    expect(await screen.findByText('No repositories imported yet.')).toBeInTheDocument()
  })

  it('shows Codespace guidance from an import rejection', async () => {
    const user = userEvent.setup()
    renderApp()
    await user.type(screen.getByRole('textbox', { name: 'Repository URL' }), 'https://example.github.dev')
    await user.click(screen.getByRole('button', { name: 'Import repository' }))
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('Import the underlying repository')).toBeInTheDocument()
    expect(within(alert).getByText('Run CodeAtlas inside the Codespace')).toBeInTheDocument()
  })

  it('rejects embedded URL credentials before making an import request', async () => {
    const user = userEvent.setup()
    let imported = false
    server.use(http.post('*/api/repos', () => {
      imported = true
      return HttpResponse.json({}, { status: 202 })
    }))
    renderApp()
    const input = screen.getByRole('textbox', { name: 'Repository URL' })
    await user.type(input, 'https://username:example-password@github.com/owner/project')
    await user.click(screen.getByRole('button', { name: 'Import repository' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('without credentials')
    expect(input).toHaveValue('')
    expect(imported).toBe(false)
  })

  it('imports a local path and shows the terminal index result with warnings', async () => {
    const user = userEvent.setup()
    renderApp()
    await user.click(screen.getByRole('button', { name: 'Local path' }))
    await user.type(screen.getByRole('textbox', { name: 'Local path' }), '/workspace/local-sample')
    await user.click(screen.getByRole('button', { name: 'Import repository' }))
    const repos = within(screen.getByRole('region', { name: 'Your repositories' }))
    const card = (await repos.findByRole('link', { name: 'local-sample' })).closest('li')!
    expect(await within(card).findByText('succeeded')).toBeInTheDocument()
    expect(within(card).getByText('1 indexing warning')).toBeInTheDocument()
    expect(await within(card).findByText('ready')).toBeInTheDocument()
  })
})

describe('Workspace', () => {
  it('opens the command palette with Ctrl+K and selects a page using the keyboard', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/#/repos/taskboard-3f9a1c2e/overview')
    renderApp()
    expect(await screen.findByRole('heading', { name: 'taskboard' })).toBeInTheDocument()
    await user.keyboard('{Control>}k{/Control}')
    const input = await screen.findByRole('combobox', { name: 'Find a page, file, symbol, or repository' })
    await user.type(input, 'settings')
    await user.keyboard('{Enter}')
    expect(await screen.findByRole('heading', { name: 'Settings', level: 1 })).toBeInTheDocument()
  })

  it('jumps with G then a page shortcut, ignores typing, and closes the context panel with Escape', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/#/repos/taskboard-3f9a1c2e/overview')
    renderApp()
    await screen.findByRole('heading', { name: 'taskboard' })
    await user.keyboard('gf')
    const input = await screen.findByRole('textbox', { name: 'Search repository' })
    await user.type(input, 'go')
    expect(input).toHaveValue('go')
    expect(screen.getByRole('heading', { name: 'Search' })).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Toggle context panel' }))
    expect(screen.getByRole('complementary', { name: 'File outline' })).toBeVisible()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('complementary', { name: 'File outline' })).not.toBeInTheDocument()
  })

  it('uses None when the AI provider is unset and saves the nullable provider value', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/#/settings')
    renderApp()
    const provider = await screen.findByRole('combobox', { name: 'Active provider' })
    expect(provider).toHaveDisplayValue('None')
    expect(screen.queryByRole('textbox', { name: 'Answer model' })).not.toBeInTheDocument()
    await user.selectOptions(provider, 'mock')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText('Settings saved')).toBeVisible()
    await user.selectOptions(provider, '')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText('Settings saved')).toBeVisible()
    const response = await fetch('http://127.0.0.1:8765/api/settings')
    expect(await response.json()).toMatchObject({ ai: { provider: null } })
  })
})

describe('Additive API fields', () => {
  it('sends a file picked in Impact as file:<file_id> from the tree', async () => {
    const user = userEvent.setup()
    let requested: string | null = null
    server.events.on('request:start', ({ request }) => {
      const url = new URL(request.url)
      if (url.pathname.endsWith('/impact')) requested = url.searchParams.get('target')
    })
    window.history.replaceState(null, '', '/#/repos/taskboard-3f9a1c2e/impact')
    renderApp()
    const select = await screen.findByRole('combobox', { name: 'Target' })
    const option = await within(select).findByRole('option', { name: 'backend/taskboard/db/models.py' })
    expect(option).toHaveValue('file:4')
    await user.selectOptions(select, 'file:4')
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    expect(await screen.findByRole('heading', { name: 'Direct dependants' })).toBeInTheDocument()
    expect(requested).toBe('file:4')
    server.events.removeAllListeners()
  })

  it('shows the recorded outcome of a quiz from item_progress', async () => {
    const response = await fetch('http://127.0.0.1:8765/api/repos/taskboard-3f9a1c2e/learning/progress', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id: 'quiz:major_components:1', kind: 'quiz', answer: ['b'] }),
    })
    expect(response.ok).toBe(true)
    const user = userEvent.setup()
    window.history.replaceState(null, '', '/#/repos/taskboard-3f9a1c2e/learn?stage=major_components')
    renderApp()
    await user.click(await screen.findByRole('button', { name: /Major components/ }))
    const outcome = (await screen.findByText(/Last result:/)).closest('p')!
    expect(outcome).toHaveTextContent('Last result: incorrect · score 0')
  })
})

describe('Endpoints that the backend has not implemented yet', () => {
  const notImplemented = (operation: string) => () => HttpResponse.json(
    { type: 'https://codeatlas.dev/problems/not-implemented', title: 'Not implemented', status: 501, detail: `${operation} is not implemented yet (planned for Phase 2).`, instance: null, operation, phase: 'Phase 2' },
    { status: 501, headers: { 'Content-Type': 'application/problem+json' } },
  )

  it('shows a 501 as a neutral notice next to the real repository statistics', async () => {
    server.use(http.get('*/api/repos/:repo_id/overview', notImplemented('get_overview')))
    window.history.replaceState(null, '', '/#/repos/taskboard-3f9a1c2e/overview')
    renderApp()
    expect(await screen.findByText('get_overview is not implemented yet (planned for Phase 2).')).toBeInTheDocument()
    expect(screen.getByText('Not available yet.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.queryByText('Request failed')).not.toBeInTheDocument()
    expect(screen.getByText('Files indexed')).toBeInTheDocument()
    expect(await screen.findByRole('rowheader', { name: 'python' })).toBeVisible()
  })

  it('keeps search settings editable when provider information is not available', async () => {
    const user = userEvent.setup()
    let saved: unknown = null
    server.use(
      http.get('*/api/providers', notImplemented('get_providers')),
      http.put('*/api/settings', async ({ request }) => {
        saved = await request.json()
        return HttpResponse.json((await (await fetch('http://127.0.0.1:8765/api/settings')).json()) as object)
      }),
    )
    window.history.replaceState(null, '', '/#/settings')
    renderApp()
    expect(await screen.findByText('get_providers is not implemented yet (planned for Phase 2).')).toBeInTheDocument()
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Default search mode' }), 'symbol')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText('Settings saved')).toBeInTheDocument()
    expect(saved).toEqual({ search: { default_mode: 'symbol', exclude_secrets_from_search: expect.any(Boolean) } })
  })
})
