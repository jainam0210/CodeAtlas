import { expect, test } from '@playwright/test'

test('F4 scrolls the Overview and the editor in their own panes at tablet width', async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 540 })
  await page.goto('/#/repos/taskboard-3f9a1c2e/overview')
  await expect(page.getByRole('heading', { name: 'Extracted from the repository' })).toBeVisible()
  const main = page.getByRole('main')
  const sidebar = page.locator('.sidebar-scroll')

  expect(await main.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true)
  expect(await sidebar.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true)
  const noDocumentOverflow = () => page.evaluate(() => {
    const root = document.documentElement
    return root.scrollHeight === root.clientHeight && root.scrollWidth === root.clientWidth
  })
  expect(await noDocumentOverflow()).toBe(true)
  const darkTrack = await main.evaluate((el) => getComputedStyle(el).scrollbarColor)
  expect(darkTrack).not.toBe('auto')
  await expect(sidebar).toHaveCSS('scrollbar-color', darkTrack)

  await page.getByRole('button', { name: 'Use light theme' }).click()
  const lightTrack = await main.evaluate((el) => getComputedStyle(el).scrollbarColor)
  expect(lightTrack).not.toBe(darkTrack)
  await expect(sidebar).toHaveCSS('scrollbar-color', lightTrack)

  await page.getByRole('list', { name: 'Repository file tree' }).getByRole('button', { name: 'README.md', exact: true }).click()
  const editor = page.locator('.cm-scroller')
  await expect(editor).toBeVisible()
  await expect(editor).toHaveCSS('scrollbar-color', lightTrack)
  await expect(main).toHaveCSS('overflow-y', 'hidden')
  expect(await noDocumentOverflow()).toBe(true)
})

test('B11 shows how the provider may use the data before consent can be given', async ({ page }) => {
  await page.goto('/#/repos/taskboard-3f9a1c2e/settings')
  const provider = page.getByRole('combobox', { name: 'Active provider' })
  const toggle = page.getByRole('switch', { name: 'AI consent' })
  const dialog = page.getByRole('dialog', { name: 'Allow AI for taskboard?' })
  const allow = dialog.getByRole('button', { name: 'Allow selected excerpts' })
  const use = async (name: string) => {
    await provider.selectOption(name)
    await page.getByRole('button', { name: 'Save settings' }).click()
    await expect(page.getByText('Settings saved')).toBeVisible()
    await expect(toggle).not.toBeChecked()
    await toggle.click()
    await expect(allow).toBeEnabled()
  }

  await use('gemini')
  await expect(dialog).toContainText('may be used by Google to improve its products')
  await dialog.getByRole('button', { name: 'Cancel' }).click()
  await expect(toggle).not.toBeChecked()

  await use('groq')
  await expect(dialog).toContainText('Groq')
  await expect(dialog).not.toContainText('Google')
  await allow.click()
  await expect(toggle).toBeChecked()

  // The grant is for Groq alone: going back to Gemini asks again, with its own notice.
  await use('gemini')
  await expect(dialog).toContainText('may be used by Google to improve its products')
})
