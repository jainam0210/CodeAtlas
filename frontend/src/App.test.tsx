import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'

import App from '@/App'
import { server } from '@/mocks/node'

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
}

describe('App', () => {
  it('lists repositories from the API', async () => {
    renderApp()
    expect(await screen.findByText('taskboard')).toBeInTheDocument()
    expect(screen.getByText('notes-cli')).toBeInTheDocument()
    expect(screen.getByText('https://github.com/example-org/taskboard')).toBeInTheDocument()
  })

  it('shows the problem detail when the request fails', async () => {
    server.use(
      http.get('*/api/repos', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Unauthorized', status: 401, detail: 'Missing or invalid session.', instance: null },
          { status: 401, headers: { 'Content-Type': 'application/problem+json' } },
        ),
      ),
    )
    renderApp()
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing or invalid session.')
  })

  it('renders an empty state', async () => {
    server.use(http.get('*/api/repos', () => HttpResponse.json([])))
    renderApp()
    expect(await screen.findByText('No repositories imported yet.')).toBeInTheDocument()
  })
})
