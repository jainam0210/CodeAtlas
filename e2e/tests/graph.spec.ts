import { expect, test } from '@playwright/test'

import type { Schema } from '../../frontend/src/api/types'

test('caps a dense graph and lets the user narrow it by node or directory', async ({ page }) => {
  const nodes = Array.from({ length: 50 }, (_, index): Schema<'GraphNode'> => ({
    id: 'file:' + (index + 1), kind: 'file', label: 'module-' + (index + 1), parent: null, path: null,
    language: null, symbol_kind: null, start_line: null, is_test: false, is_entry_point: false,
    metrics: { pagerank: null, betweenness: null, in_degree: null, out_degree: null, scc_id: null }, unresolved_out: 0,
  }))
  const edges = nodes.flatMap((from) => nodes.filter((to) => from !== to).map((to): Schema<'GraphEdge'> => ({
    id: from.id + '->' + to.id, source: from.id, target: to.id, type: 'imports', confidence: 'confirmed',
    confidence_counts: { confirmed: 1, inferred: 0, unresolved: 0 }, line: 1, count: 1,
  })))
  const graph: Schema<'GraphResponse'> = {
    view: 'file', focus: null, depth: 2, nodes, edges, truncated: false, total_nodes: nodes.length,
    total_edges: edges.length, commit: null,
  }
  await page.addInitScript((denseGraph) => {
    const fetchOriginal = window.fetch.bind(window)
    window.fetch = (input, init) => {
      const url = new URL(input instanceof Request ? input.url : input.toString(), window.location.href)
      if (url.pathname.endsWith('/graph') && url.searchParams.get('view') === 'file' && !url.searchParams.has('focus')) {
        return Promise.resolve(Response.json(denseGraph))
      }
      return fetchOriginal(input, init)
    }
  }, graph)

  await page.goto('/#/repos/taskboard-3f9a1c2e/dependencies')
  await expect(page.getByText(/Showing 2000 of 2500 graph elements/)).toBeVisible()
  await expect(page.locator('.graph-count')).toHaveText('50 nodes · 1950 edges')
  const browser = page.locator('.graph-node-list')
  await browser.getByText('Browse nodes and edges').click()
  await expect(browser.getByRole('button', { name: /^Expand module-/ })).toHaveCount(40)
  await browser.getByRole('button', { name: 'Next graph items' }).click()
  await expect(browser.getByRole('button', { name: 'Expand module-41' })).toBeVisible()
  await browser.getByRole('button', { name: 'Previous graph items' }).click()
  const focused = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/graph') && url.searchParams.get('focus') === 'file:1'
  })
  await browser.getByRole('button', { name: 'Expand module-1', exact: true }).click()
  expect(await (await focused).json()).toMatchObject({ focus: 'file:1' })
  await expect(page.getByRole('button', { name: 'Clear graph focus' })).toBeVisible()
  await expect(page.getByText(/Showing 2000 of 2500 graph elements/)).toBeHidden()

  const grouped = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/graph') && url.searchParams.get('view') === 'package'
  })
  await page.getByRole('button', { name: 'Packages' }).click()
  expect(await (await grouped).json()).toMatchObject({ view: 'package', focus: null })
})
