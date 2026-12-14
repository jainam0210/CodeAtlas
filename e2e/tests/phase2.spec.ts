import { readFile } from 'node:fs/promises'

import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

import type { Schema } from '../../frontend/src/api/types'

const repo = 'taskboard-3f9a1c2e'
const workspace = '/#/repos/' + repo

function nav(page: Page, name: string) {
  return page.getByRole('navigation', { name: 'Repository pages' }).getByRole('link', { name, exact: true })
}

test('searches with semantic, hybrid and graph-assisted retrieval in mock mode', async ({ page }) => {
  await page.goto(workspace + '/search')
  await page.getByRole('textbox', { name: 'Search repository' }).fill('create_task')
  for (const [label, mode] of [['Semantic', 'semantic'], ['Hybrid', 'hybrid'], ['Hybrid + graph', 'hybrid_graph']]) {
    const result = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return url.pathname.endsWith('/search') && url.searchParams.get('mode') === mode
    })
    await page.getByRole('button', { name: label, exact: true }).click()
    if (mode === 'semantic') await page.getByRole('button', { name: 'Search', exact: true }).click()
    const response = await result
    expect(response.ok()).toBe(true)
    const body = await response.json() as Schema<'SearchPage'>
    expect(body.mode).toBe(mode)
    expect(body.total).toBeGreaterThan(0)
    await expect(page.getByText(new RegExp('^' + body.total + ' results'))).toBeVisible()
    const ranked = page.locator('.result-card').first()
    await ranked.getByText('Ranking signals').click()
    await expect(ranked.getByText(/^semantic \d/)).toBeVisible()
  }
})

test('generates an interpretation, follows an answer citation, and records practice in mock mode', async ({ page }) => {
  await page.goto(workspace + '/settings')
  const provider = page.getByRole('combobox', { name: 'Active provider' })
  await expect(provider).toHaveValue('')
  await provider.selectOption('mock')
  await page.getByRole('button', { name: 'Save settings' }).click()
  await expect(page.getByText('Settings saved')).toBeVisible()
  await page.getByRole('switch', { name: 'AI consent' }).click()
  const consent = page.getByRole('dialog', { name: 'Allow AI for taskboard?' })
  await expect(consent.getByText('mock-answer')).toBeVisible()
  await consent.getByRole('button', { name: 'Allow selected excerpts' }).click()
  await expect(page.getByRole('switch', { name: 'AI consent' })).toBeChecked()

  await nav(page, 'Overview').click()
  await expect(page.getByRole('heading', { name: 'Extracted from the repository' })).toBeVisible()
  await page.getByRole('button', { name: 'Generate', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Extracted from the repository' })).toBeVisible()
  await expect(page.getByText('Authentication', { exact: true })).toBeVisible()

  await nav(page, 'Ask').click()
  const question = 'How does the route create a task?'
  await page.getByRole('textbox', { name: 'Question' }).fill(question)
  await page.getByRole('button', { name: 'Send' }).click()
  const exchange = page.locator('.exchange').filter({ has: page.getByRole('heading', { name: question }) })
  await expect(exchange.getByText('mock / mock-answer')).toBeVisible()
  await exchange.getByRole('button', { name: 'Save answer', exact: true }).click()
  await expect(exchange.getByRole('button', { name: 'Saved', exact: true })).toBeDisabled()
  await exchange.getByRole('button', { name: /backend\/taskboard\/api\/routes\.py:18–23/ }).click()
  await expect(page).toHaveURL(/\/source\?path=backend%2Ftaskboard%2Fapi%2Froutes\.py&line=18&end=23$/)
  await expect(page.locator('.cm-content')).toContainText('create_task')

  await nav(page, 'Learn').click()
  await page.getByRole('navigation', { name: 'Learning stages' }).getByRole('button', { name: /Major components/ }).click()
  await page.getByRole('radio', { name: 'backend/taskboard/services/tasks.py' }).check()
  await page.getByRole('button', { name: 'Check answer', exact: true }).click()
  await expect(page.getByText('Correct', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Mark completed', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Completed', exact: true })).toBeDisabled()

  await nav(page, 'Interview').click()
  const interview = page.locator('.interview-card').filter({ hasText: 'Walk me through what happens when a client creates a task.' })
  await interview.getByRole('button', { name: 'Reveal answer' }).click()
  await expect(interview.getByRole('button', { name: 'Hide answer' })).toBeVisible()
  await interview.getByRole('button', { name: 'Rate 3 out of 5' }).click()
  await expect(interview.getByRole('button', { name: 'Rate 3 out of 5' })).toHaveAttribute('aria-pressed', 'true')
  await interview.getByRole('button', { name: 'Explain back' }).click()
  await interview.getByRole('textbox', { name: 'Your answer' }).fill('create_task hands off to the service.')
  await interview.getByRole('button', { name: 'Grade with AI' }).click()
  await expect(interview.getByText('Score 3')).toBeVisible()

  await nav(page, 'Export').click()
  await page.getByRole('button', { name: /Saved answers/ }).click()
  const markdownReady = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download export' }).click()
  const markdown = await markdownReady
  expect(markdown.suggestedFilename()).toMatch(/saved_answers\.md$/)
  const contents = await readFile((await markdown.path())!, 'utf8')
  expect(contents).toContain(question)
  expect(contents).toMatch(/backend\/taskboard\/api\/routes\.py:18-23@[a-f0-9]+/)

  await page.getByRole('combobox', { name: 'Format' }).selectOption('json')
  const jsonReady = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download export' }).click()
  const json = await jsonReady
  expect(JSON.parse(await readFile((await json.path())!, 'utf8'))).toMatchObject({
    kind: 'saved_answers',
    repo_id: repo,
    payload: expect.arrayContaining([expect.objectContaining({ question })]),
  })
})
