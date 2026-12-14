import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { HttpResponse, http } from 'msw'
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
    server.use(http.get('*/api/repos', () => HttpResponse.json(
      { type: 'about:blank', title: 'Unauthorized', status: 401, detail: 'Missing or invalid session.', instance: null },
      { status: 401, headers: { 'Content-Type': 'application/problem+json' } },
    )))
    renderApp()
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing or invalid session.')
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
})
