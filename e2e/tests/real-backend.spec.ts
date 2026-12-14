import { readFileSync } from 'node:fs'
import path from 'node:path'

import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

import { E2E_TOKEN, PYTHON_FIXTURE, REPO_ROOT } from '../support/env'

/**
 * Real backend, no MSW: the built SPA served by the FastAPI app. Imports a git copy of
 * evals/fixtures/python through the UI and checks that each Phase 1 page shows the data the
 * backend returns for it.
 */
const phase2 = JSON.parse(readFileSync(path.join(REPO_ROOT, 'frontend', 'src', 'mocks', 'phase2-operations.json'), 'utf-8')) as { operations: string[] }

function nav(page: Page, label: string) {
  return page.getByRole('navigation', { name: 'Repository pages' }).getByRole('link', { name: label, exact: true })
}

test('imports evals/fixtures/python through the UI and loads real data on every Phase 1 page', async ({ page }) => {
  test.setTimeout(120_000)
  const pageErrors: string[] = []
  const failures: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('response', async (response) => {
    const url = new URL(response.url())
    if (!url.pathname.startsWith('/api/') || response.status() < 400) return
    // A 501 is allowed only from an operation that the Phase 2 list names.
    if (response.status() === 501) {
      const body = (await response.json().catch(() => ({}))) as { operation?: string }
      if (body.operation && phase2.operations.includes(body.operation)) return
    }
    failures.push(`${response.status()} ${url.pathname}${url.search}`)
  })

  // Session: the tokenized URL sets the HttpOnly cookie and redirects to the SPA.
  await page.goto('/?token=' + encodeURIComponent(E2E_TOKEN))
  await expect(page).toHaveURL(/\/(#\/)?$/)
  await expect(page.getByRole('heading', { name: 'Repositories', level: 1 })).toBeVisible()

  // Import through the UI and follow the job stream to `ready`.
  await page.getByRole('button', { name: 'Local path' }).click()
  await page.getByRole('textbox', { name: 'Local path' }).fill(PYTHON_FIXTURE)
  await page.getByRole('button', { name: 'Import repository' }).click()
  const list = page.getByRole('region', { name: 'Your repositories' })
  const card = list.getByRole('listitem').filter({ has: page.getByRole('link', { name: 'python-fixture', exact: true }) })
  await expect(card.getByText('ready', { exact: true })).toBeVisible({ timeout: 60_000 })
  await expect(card.getByText(/8 files · \d+ lines/)).toBeVisible()
  await card.getByRole('link', { name: 'python-fixture', exact: true }).click()
  await expect(page).toHaveURL(/#\/repos\/python-fixture-[0-9a-f]{8}\/overview$/)
  const repoId = /#\/repos\/([^/]+)\//.exec(page.url())![1]!
  const api = async <T,>(route: string) => {
    const response = await page.request.get(`/api/repos/${repoId}${route}`)
    expect(response.ok(), route).toBe(true)
    return (await response.json()) as T
  }

  // Overview: real statistics from the repository detail; the overview facts are Phase 2.
  const detail = await api<{ status: string; stats: { files: number; loc: number; symbols: number; edges: number }; capabilities: { git: boolean } }>('')
  expect(detail.status).toBe('ready')
  expect(detail.capabilities.git).toBe(true)
  await expect(page.getByRole('heading', { name: 'python-fixture', level: 1 })).toBeVisible()
  const metrics = page.locator('.metrics-strip')
  for (const [label, value] of [['Files indexed', detail.stats.files], ['Lines of code', detail.stats.loc], ['Symbols', detail.stats.symbols], ['Relationships', detail.stats.edges]] as const) {
    await expect(metrics.locator('.metric').filter({ hasText: label }).locator('strong')).toHaveText(value.toLocaleString('en-US'))
  }
  expect(detail.stats.symbols).toBeGreaterThan(0)
  await expect(page.getByText('Not available yet.')).toBeVisible()
  await expect(page.getByText("get_overview is not implemented yet (planned for Phase 2).")).toBeVisible()

  // Source: open a file from the explorer and read its real text and outline.
  const tree = page.getByRole('list', { name: 'Repository file tree' })
  const folder = tree.getByRole('button', { name: 'pkg', exact: true })
  if ((await folder.getAttribute('aria-expanded')) !== 'true') await folder.click()
  await tree.getByRole('button', { name: 'base.py', exact: true }).click()
  await expect(page).toHaveURL(/\/source\?path=pkg%2Fbase\.py/)
  const file = await api<{ text: string; outline: { name: string }[] }>('/file?path=pkg/base.py')
  expect(file.outline.map((item) => item.name)).toEqual(['shared', 'Base'])
  await expect(page.locator('.cm-content')).toContainText('class Base:')
  await expect(page.locator('.cm-content')).toContainText('return shared()')

  // Dependency graph: the canvas renders the backend's file graph.
  await nav(page, 'Dependencies').click()
  await expect(page.getByRole('heading', { name: 'Dependency graph' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Interactive relationship graph' }).locator('canvas').first()).toBeVisible()
  const graph = await api<{ nodes: { label: string }[]; edges: unknown[] }>('/graph?view=file&depth=2&direction=both&min_confidence=unresolved&max_nodes=300')
  expect(graph.edges.length).toBeGreaterThan(0)
  await expect(page.locator('.graph-count')).toHaveText(`${graph.nodes.length} nodes · ${graph.edges.length} edges`)
  await page.getByText('Browse nodes and edges').click()
  await expect(page.locator('.graph-node-list').getByRole('button', { name: 'base.py', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Packages' }).click()
  await expect(page.locator('.graph-count')).toHaveText(/^[1-9]\d* nodes · \d+ edges$/)

  // Search: keyword results from the FTS index.
  await nav(page, 'Search').click()
  await page.getByRole('textbox', { name: 'Search repository' }).fill('shared')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const search = await api<{ total: number; mode: string }>('/search?q=shared&mode=keyword&page=1&page_size=20')
  expect(search.total).toBeGreaterThan(0)
  await expect(page.getByText(new RegExp(`^${search.total} results · [\\d.]+ ms$`))).toBeVisible()
  await expect(page.locator('.result-card').first()).toBeVisible()
  await expect(page.locator('.result-card').filter({ hasText: 'pkg/base.py' }).first()).toBeVisible()

  // Impact: a file picked from the tree is sent as file:<file_id>.
  await nav(page, 'Impact').click()
  const target = page.getByRole('combobox', { name: 'Target' })
  const option = target.getByRole('option', { name: 'pkg/base.py', exact: true })
  await expect(option).toHaveAttribute('value', /^file:\d+$/)
  await target.selectOption({ label: 'pkg/base.py' })
  const impactRequest = page.waitForRequest((request) => new URL(request.url()).pathname.endsWith('/impact'))
  await page.getByRole('button', { name: 'Analyze' }).click()
  const targetId = new URL((await impactRequest).url()).searchParams.get('target')!
  const impact = await api<{ direct: { label: string }[]; transitive: unknown[] }>(`/impact?target=${targetId}&depth=5&min_confidence=inferred&max_nodes=300`)
  expect(impact.direct.length).toBeGreaterThan(0)
  const direct = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Direct dependants' }) })
  await expect(direct.locator('.pill').first()).toHaveText(String(impact.direct.length))
  const listed = direct.locator('summary .mono')
  await expect(listed).toHaveCount(impact.direct.length)
  expect((await listed.allInnerTexts()).sort()).toEqual(impact.direct.map((item) => item.label).sort())
  expect(await listed.allInnerTexts()).toContain('pkg/middle.py')

  // Git insights: the two fixture commits.
  await nav(page, 'Git insights').click()
  await expect(page.getByRole('heading', { name: 'Git insights' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Weekly commits and files changed' })).toBeVisible()
  await expect(page.getByText('Add the public API module')).toBeVisible()
  await expect(page.getByText('Add the package core')).toBeVisible()
  await expect(page.getByText(/^2 commits analyzed over 12 months/)).toBeVisible()
  const hotspots = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Hotspots' }) })
  await expect(hotspots.getByRole('row')).toHaveCount((await api<{ items: unknown[] }>('/git/hotspots')).items.length + 1)

  expect(failures).toEqual([])
  expect(pageErrors).toEqual([])
})
