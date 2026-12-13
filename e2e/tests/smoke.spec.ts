import { expect, test } from '@playwright/test'

test('app loads and lists repositories from the mock API', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (err) => errors.push(err.message))

  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'CodeAtlas' })).toBeVisible()
  const items = page.getByRole('listitem')
  await expect(items).toHaveCount(2)
  await expect(items.filter({ hasText: 'taskboard' })).toContainText('ready')
  await expect(items.filter({ hasText: 'notes-cli' })).toContainText('error')
  await expect(page.getByText('https://github.com/example-org/taskboard')).toBeVisible()
  expect(errors).toEqual([])
})

test('mock API answers with problem JSON for unknown repositories', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('listitem')).toHaveCount(2)
  const result = await page.evaluate(async () => {
    const res = await fetch('/api/repos/missing-00000000')
    return { status: res.status, type: res.headers.get('content-type'), body: await res.json() }
  })
  expect(result.status).toBe(404)
  expect(result.type).toContain('application/problem+json')
  expect(result.body.detail).toContain('was not found')
})
