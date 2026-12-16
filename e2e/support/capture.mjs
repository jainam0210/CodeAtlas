/**
 * Capture the README screenshots and the demo GIF from a running CodeAtlas server.
 * Not a test: run it by hand against an indexed pallets/flask. See docs/assets/README.md.
 *
 *   node support/capture.mjs <sign-in URL> <repo id> <output directory>
 *
 * Ask uses the mock provider, so the server needs CODEATLAS_MOCK_PROVIDER=1. ffmpeg must be
 * on PATH: it reduces the PNGs to a palette and turns the recording into a GIF.
 */
import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, renameSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

import { chromium } from '@playwright/test'

const [signIn, repo, out] = process.argv.slice(2)
if (!signIn || !repo || !out) {
  console.error('usage: node support/capture.mjs <sign-in URL> <repo id> <output directory>')
  process.exit(2)
}
const size = { width: 1360, height: 850 }
const question = 'Where is the session cookie signed and saved?'
const work = mkdtempSync(path.join(tmpdir(), 'codeatlas-capture-'))
mkdirSync(out, { recursive: true })

const browser = await chromium.launch()

async function session(recordVideo) {
  const context = await browser.newContext({ viewport: size, ...(recordVideo ? { recordVideo: { dir: work, size } } : {}) })
  const page = await context.newPage()
  await page.goto(signIn)
  await page.getByRole('heading', { name: 'Repositories', level: 1 }).waitFor()
  const go = async (name, query = '') => {
    await page.evaluate((hash) => { location.hash = hash }, `#/repos/${repo}/${name}${query}`)
    await page.waitForLoadState('networkidle')
  }
  const proof = await page.evaluate(() => sessionStorage.getItem('codeatlas-session'))
  const api = async (route) => {
    const response = await page.request.get(`${new URL(signIn).origin}/api/repos/${repo}${route}`, {
      headers: { 'X-CodeAtlas-Origin-Proof': proof },
    })
    if (!response.ok()) throw new Error(`${route}: ${response.status()}`)
    return response.json()
  }
  return { context, page, go, api }
}

async function useMockProvider({ page, go }) {
  await go('settings')
  await page.getByRole('combobox', { name: 'Active provider' }).selectOption('mock')
  await page.getByRole('button', { name: 'Save settings' }).click()
  await page.getByText('Settings saved').waitFor()
  const consent = page.getByRole('switch', { name: 'AI consent' })
  if (await consent.getAttribute('aria-checked') === 'true') return
  await consent.click()
  await page.getByRole('button', { name: 'Allow selected excerpts' }).click()
}

async function ask({ page, go }) {
  await go('ask')
  await page.getByRole('textbox', { name: 'Question' }).fill(question)
  await page.getByRole('button', { name: 'Send' }).click()
  await page.locator('.answer .citations button').first().waitFor()
}

async function search({ page, go }, text) {
  await go('search')
  await page.getByRole('button', { name: 'Semantic', exact: true }).click()
  await page.getByRole('textbox', { name: 'Search repository' }).fill(text)
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.locator('.result-card').first().waitFor()
}

async function dependencies({ page, go }, target) {
  await go('dependencies', `?target=${encodeURIComponent(target)}`)
  await page.getByRole('button', { name: 'Filters' }).click()
  await page.getByRole('combobox', { name: 'Depth' }).selectOption('1')
  await page.waitForLoadState('networkidle')
  await page.getByRole('region', { name: 'Interactive relationship graph' }).locator('canvas').first().waitFor()
  await page.waitForTimeout(1500) // the layout is animated
}

async function impact({ page, go }, target) {
  await go('impact', `?target=${encodeURIComponent(target)}`)
  await page.getByRole('combobox', { name: 'Depth' }).selectOption('1')
  await page.waitForLoadState('networkidle')
  await page.getByRole('heading', { name: 'Direct dependants' }).waitFor()
  await page.waitForTimeout(1200)
}

const fileId = (nodes, wanted) => {
  for (const node of nodes) {
    if (node.path === wanted) return node.file_id
    const found = fileId(node.children ?? [], wanted)
    if (found != null) return found
  }
  return null
}

// -- stills ---------------------------------------------------------------------------------
const still = await session(false)
const { page, go, api } = still
const tree = await api('/tree')
const target = `file:${fileId(tree.children ?? [tree], 'src/flask/sessions.py')}`
await useMockProvider(still)

async function shot(name) {
  await page.mouse.move(0, 0)
  await page.waitForTimeout(900) // graph layout and fonts settle
  const raw = path.join(work, `${name}.png`)
  await page.screenshot({ path: raw })
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', raw, '-vf', 'split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];[b][p]paletteuse=dither=none', path.join(out, `${name}.png`)])
}

await go('overview')
await page.getByRole('heading', { name: 'Extracted from the repository' }).waitFor()
await shot('overview')
await dependencies(still, target)
await shot('dependencies')
await go('architecture')
await page.getByRole('region', { name: 'Interactive relationship graph' }).locator('canvas').first().waitFor()
await page.waitForTimeout(1500)
await shot('architecture')
await search(still, question)
await shot('search')
await ask(still)
await shot('ask')
await page.locator('.answer .citations button').first().click()
await page.locator('.source-line-highlight').first().waitFor()
await shot('source-citation')
await impact(still, target)
await shot('impact')
await go('learn')
await page.getByRole('navigation', { name: 'Learning stages' }).getByRole('button').nth(3).click()
await shot('learn')
await go('interview')
await page.getByRole('button', { name: 'Reveal answer' }).nth(1).click()
await shot('interview')
await still.context.close()

// -- GIF ------------------------------------------------------------------------------------
const film = await session(true)
const started = Date.now()
const hold = (ms) => film.page.waitForTimeout(ms)
await film.go('overview')
await film.page.getByRole('heading', { name: 'Extracted from the repository' }).waitFor()
const skip = (Date.now() - started) / 1000
await hold(2200)
await dependencies(film, target)
await hold(1800)
await search(film, question)
await hold(2600)
await ask(film)
await hold(2600)
await film.page.locator('.answer .citations button').first().click()
await film.page.locator('.source-line-highlight').first().waitFor()
await hold(2800)
await impact(film, target)
await hold(2800)
const video = film.page.video()
await film.context.close()
renameSync(await video.path(), path.join(work, 'demo.webm'))
await browser.close()
execFileSync('ffmpeg', ['-v', 'error', '-y', '-ss', String(skip), '-i', path.join(work, 'demo.webm'), '-vf',
  'fps=3,hqdn3d=3:3:12:12,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=48:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle',
  path.join(out, 'demo.gif')])
rmSync(work, { recursive: true, force: true })
