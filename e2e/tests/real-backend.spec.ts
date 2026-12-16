import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'

import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

import type { AskEvent, Schema } from '../../frontend/src/api/types'
import { E2E_ROOT, E2E_TOKEN, PYTHON_FIXTURE } from '../support/env'

function nav(page: Page, label: string) {
  return page.getByRole('navigation', { name: 'Repository pages' }).getByRole('link', { name: label, exact: true })
}

test('imports the Python fixture and uses the real API from overview through export', async ({ page }, testInfo) => {
  test.setTimeout(120_000)
  // Each retry imports a fresh path into the shared test server's registry.
  const sourcePath = testInfo.retry ? path.join(E2E_ROOT, `retry-${testInfo.retry}`, path.basename(PYTHON_FIXTURE)) : PYTHON_FIXTURE
  if (testInfo.retry) cpSync(PYTHON_FIXTURE, sourcePath, { recursive: true })
  const pageErrors: string[] = []
  const failures: string[] = []
  const progressStreams: Promise<string>[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('response', (response) => {
    const url = new URL(response.url())
    if (response.ok() && /^\/api\/jobs\/\d+\/events$/.test(url.pathname)) {
      progressStreams.push(response.text().catch(() => ''))
    }
    if (!url.pathname.startsWith('/api/') || response.status() < 400) return
    failures.push(`${response.status()} ${url.pathname}${url.search}`)
  })

  // Session: the tokenized URL sets the HttpOnly cookie and redirects to the SPA.
  await page.goto('/?token=' + encodeURIComponent(E2E_TOKEN))
  await expect(page).toHaveURL(/\/(#\/)?$/)
  await expect(page.getByRole('heading', { name: 'Repositories', level: 1 })).toBeVisible()

  // Import through the UI and follow the job stream to `ready`.
  await page.getByRole('button', { name: 'Local path' }).click()
  await page.getByRole('textbox', { name: 'Local path' }).fill(sourcePath)
  await page.getByRole('button', { name: 'Import repository' }).click()
  const list = page.getByRole('region', { name: 'Your repositories' })
  const card = list.getByRole('listitem').filter({ hasText: sourcePath }).filter({ has: page.getByRole('link', { name: 'python-fixture', exact: true }) })
  await expect(card.getByText('succeeded', { exact: true })).toBeVisible({ timeout: 60_000 })
  await expect(card.getByText('ready', { exact: true })).toBeVisible({ timeout: 60_000 })
  expect((await Promise.all(progressStreams)).some((stream) => stream.includes('event: progress\n') && stream.includes('event: done\n'))).toBe(true)
  await expect(card.getByText(/8 files · \d+ lines/)).toBeVisible()
  await card.getByRole('link', { name: 'python-fixture', exact: true }).click()
  await expect(page).toHaveURL(/#\/repos\/python-fixture-[0-9a-f]{8}\/overview$/)
  const repoId = /#\/repos\/([^/]+)\//.exec(page.url())![1]!
  const originProof = await page.evaluate(() => sessionStorage.getItem('codeatlas-session'))
  expect(originProof).toMatch(/^[a-f0-9]{64}$/)
  const api = async <T,>(route: string) => {
    const response = await page.request.get(`/api/repos/${repoId}${route}`, { headers: { 'X-CodeAtlas-Origin-Proof': originProof! } })
    expect(response.ok(), route).toBe(true)
    return (await response.json()) as T
  }

  // Overview: validate repository statistics and the availability of extracted facts.
  const detail = await api<{ status: string; stats: { files: number; loc: number; symbols: number; edges: number }; capabilities: { git: boolean } }>('')
  expect(detail.status).toBe('ready')
  expect(detail.capabilities.git).toBe(true)
  await expect(page.getByRole('heading', { name: 'python-fixture', level: 1 })).toBeVisible()
  const metrics = page.locator('.metrics-strip')
  for (const [label, value] of [['Files indexed', detail.stats.files], ['Lines of code', detail.stats.loc], ['Symbols', detail.stats.symbols], ['Relationships', detail.stats.edges]] as const) {
    await expect(metrics.locator('.metric').filter({ hasText: label }).locator('strong')).toHaveText(value.toLocaleString('en-US'))
  }
  expect(detail.stats.symbols).toBeGreaterThan(0)
  await expect(page.getByRole('rowheader', { name: 'python' })).toBeVisible()
  const overview = await api<Schema<'OverviewResponse'>>('/overview?ai=false')
  expect(overview.ai_status).toBe('not_requested')
  await expect(page.getByRole('heading', { name: 'Extracted from the repository' })).toBeVisible()
  const python = overview.extracted.languages.find((entry) => entry.language === 'python')!
  const indexedLanguages = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Indexed languages' }) })
  await expect(indexedLanguages.getByText(new RegExp(`${python.bytes.toLocaleString('en-US')} bytes`))).toBeVisible()
  const mainModule = overview.extracted.major_modules[0]!
  await expect(page.getByRole('link', { name: mainModule.name, exact: true })).toHaveAttribute('href', /\/architecture\?target=subsystem%3A/)
  const startingPoints = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Suggested starting points' }) })
  expect(overview.extracted.starting_points.length).toBeGreaterThan(0)
  for (const point of overview.extracted.starting_points) {
    await expect(startingPoints.getByRole('button', { name: point.path, exact: true })).toBeVisible()
  }

  // Dependency graph: scope the backend graph and open a file from a node.
  await nav(page, 'Dependencies').click()
  await expect(page.getByRole('heading', { name: 'Dependency graph' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Interactive relationship graph' }).locator('canvas').first()).toBeVisible()
  const graph = await api<Schema<'GraphResponse'>>('/graph?view=file&depth=2&direction=both&min_confidence=unresolved&max_nodes=300')
  expect(graph.edges.length).toBeGreaterThan(0)
  await expect(page.locator('.graph-count')).toHaveText(`${graph.nodes.length} nodes · ${graph.edges.length} edges`)
  const base = graph.nodes.find((node) => node.path === 'pkg/base.py')
  expect(base?.id).toMatch(/^file:\d+$/)
  const browse = page.locator('.graph-node-list')
  await browse.getByText('Browse nodes and edges').click()
  const focusedGraph = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname.endsWith('/graph') && url.searchParams.get('focus') === base?.id
  })
  await browse.getByRole('button', { name: 'Expand base.py', exact: true }).click()
  expect((await (await focusedGraph).json()) as Schema<'GraphResponse'>).toMatchObject({ focus: base?.id })
  const [sourceGraph] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/graph') && new URL(response.url()).searchParams.get('view') === 'package'),
    page.getByRole('button', { name: 'Packages' }).click(),
  ])
  expect((await sourceGraph.json()) as Schema<'GraphResponse'>).toMatchObject({ view: 'package' })
  await expect(page.locator('.graph-count')).toHaveText(/^[1-9]\d* nodes · \d+ edges$/)
  await page.getByRole('button', { name: 'Files', exact: true }).click()
  await expect(browse).toBeVisible()
  if (await browse.getAttribute('open') === null) await browse.getByText('Browse nodes and edges').click()
  await browse.getByRole('button', { name: 'base.py', exact: true }).click()
  await page.getByRole('complementary', { name: 'Graph details' }).getByRole('button', { name: 'Open source' }).click()
  await expect(page).toHaveURL(/\/source\?path=pkg%2Fbase\.py/)
  const file = await api<Schema<'FileContent'>>('/file?path=pkg/base.py')
  expect(file.outline.map((item) => item.name)).toEqual(['shared', 'Base'])
  await expect(page.locator('.cm-content')).toContainText('class Base:')
  await expect(page.locator('.cm-content')).toContainText('return shared()')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('complementary', { name: 'Graph details' })).toBeHidden()

  // Search: the default mode is semantic. This server has no embeddings, so the page answers with
  // keyword results from the FTS index and says so.
  await nav(page, 'Search').click()
  await page.getByRole('textbox', { name: 'Search repository' }).fill('shared')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const search = await api<{ total: number; mode: string }>('/search?q=shared&mode=keyword&page=1&page_size=20')
  expect(search.total).toBeGreaterThan(0)
  await expect(page.getByText(new RegExp(`^${search.total} results · [\\d.]+ ms · Keyword search$`))).toBeVisible()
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

  await nav(page, 'Architecture').click()
  await expect(page.getByRole('heading', { name: 'Layer observations' })).toBeVisible()
  const architectureCanvas = page.getByRole('region', { name: 'Interactive relationship graph' }).locator('canvas').first()
  await expect(architectureCanvas).toBeVisible()
  function architectureScope(focus?: string) {
    return page.waitForResponse((response) => {
      const url = new URL(response.url())
      return url.pathname.endsWith('/graph') && url.searchParams.get('view') === 'architecture' &&
        url.searchParams.get('group_depth') === '1' && url.searchParams.get('focus') === (focus ?? null)
    })
  }
  await page.getByRole('button', { name: 'Filters' }).click()
  const regrouped = architectureScope()
  await page.getByRole('combobox', { name: 'Grouping depth' }).selectOption('1')
  const groupedGraph = await (await regrouped).json() as Schema<'GraphResponse'>
  const groupedArch = await api<Schema<'ArchitectureResponse'>>('/architecture?group_depth=1')
  expect(groupedArch.group_depth).toBe(1)
  expect(groupedGraph.nodes.filter((node) => node.kind === 'subsystem').map((node) => node.id).sort())
    .toEqual(groupedArch.subsystems.map((system) => system.id).sort())
  const system = groupedArch.subsystems[0]!
  await page.getByRole('button', { name: 'Layers', exact: true }).click()
  const scopedSystem = architectureScope(system.id)
  await page.getByRole('button', { name: system.name, exact: true }).click()
  expect(await (await scopedSystem).json()).toMatchObject({ focus: system.id })
  await expect(architectureCanvas).toBeVisible()
  await page.getByRole('button', { name: 'Layers', exact: true }).click()
  const layerId = `layer:${system.layer}`
  const scopedLayer = architectureScope(layerId)
  await page.getByRole('button', { name: `Focus ${system.layer.replaceAll('_', ' ')} layer` }).click()
  expect(await (await scopedLayer).json()).toMatchObject({ focus: layerId })

  await nav(page, 'Call graph').click()
  await expect(page.getByText('Static call graph — not a runtime trace')).toBeVisible()
  await page.getByText('Repository graph metrics').click()
  const graphMetrics = await api<Schema<'MetricsResponse'>>('/metrics')
  await expect(page.getByText(`${graphMetrics.node_count} nodes · ${graphMetrics.edge_count} relationships · condensation depth ${graphMetrics.condensation_depth}`)).toBeVisible()

  await nav(page, 'Settings').click()
  const provider = page.getByRole('combobox', { name: 'Active provider' })
  await expect(provider).toHaveValue('')
  await provider.selectOption('mock')
  await page.getByRole('button', { name: 'Save settings' }).click()
  await expect(page.getByText('Settings saved')).toBeVisible()
  await page.getByRole('switch', { name: 'AI consent' }).click()
  const consent = page.getByRole('dialog', { name: 'Allow AI for python-fixture?' })
  await expect(consent.getByText('mock-answer')).toBeVisible()
  await consent.getByRole('button', { name: 'Allow selected excerpts' }).click()
  await expect(page.getByRole('switch', { name: 'AI consent' })).toBeChecked()

  await nav(page, 'Ask').click()
  const question = 'What does Base.work in pkg/base.py call?'
  await page.getByRole('textbox', { name: 'Question' }).fill(question)
  const [stream] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/ask')).then((response) => response.text()),
    page.getByRole('button', { name: 'Send' }).click(),
  ])
  const exchange = page.locator('.exchange').filter({ has: page.getByRole('heading', { name: question }) })
  await expect(exchange.getByText('mock / mock-answer')).toBeVisible()
  const events = stream.split('\n').filter((line) => line.startsWith('data: ')).map((line) => JSON.parse(line.slice(6)) as AskEvent)
  expect(events.some((event) => event.type === 'delta')).toBe(true)
  const final = events.find((event) => event.type === 'final')!
  expect(final.answer.insufficient_evidence).toBe(false)
  const citation = final.answer.citations[0]!
  expect(citation.commit).toMatch(/^[a-f0-9]{40}$/)
  await exchange.getByRole('button', { name: 'Save answer' }).click()
  await expect(exchange.getByRole('button', { name: 'Saved', exact: true })).toBeDisabled()
  const label = citation.path + ':' + citation.start_line + (citation.end_line === citation.start_line ? '' : '–' + citation.end_line)
  await exchange.locator('.answer').getByRole('button', { name: label, exact: true }).click()
  await expect(page).toHaveURL(/\/source\?path=/)
  const source = new URLSearchParams(new URL(page.url()).hash.split('?')[1])
  expect(source.get('path')).toBe(citation.path)
  expect(source.get('line')).toBe(String(citation.start_line))
  expect(source.get('end')).toBe(String(citation.end_line))
  await expect(page.locator('.cm-line.source-line-highlight').first()).toBeVisible()

  await nav(page, 'Learn').click()
  const learning = await api<Schema<'LearningResponse'>>('/learning?level=beginner')
  const stage = learning.stages.find((item) => item.quizzes.some((quiz) => quiz.origin === 'graph' && !quiz.multiple))!
  const quiz = stage.quizzes.find((item) => item.origin === 'graph' && !item.multiple)!
  await page.getByRole('navigation', { name: 'Learning stages' }).getByRole('button', { name: new RegExp(stage.title) }).click()
  const quizForm = page.locator('form.exercise').filter({ has: page.getByText(quiz.question, { exact: true }) })
  const optionLabel = quiz.options.find((option) => option.text === quiz.evidence[0]?.path)?.text ?? quiz.options[0]!.text
  await quizForm.getByRole('radio', { name: optionLabel, exact: true }).check()
  const checked = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/learning/progress'))
  await quizForm.getByRole('button', { name: 'Check answer' }).click()
  const result = await (await checked).json() as Schema<'ProgressResponse'>
  expect(result.item_id).toBe(quiz.id)
  expect(typeof result.correct).toBe('boolean')
  await expect(quizForm.getByText(result.correct ? 'Correct' : 'Incorrect', { exact: true })).toBeVisible()
  const recorded = await api<Schema<'LearningResponse'>>('/learning?level=beginner')
  expect(recorded.item_progress[quiz.id]).toMatchObject({ status: result.status, score: result.score })

  await nav(page, 'Interview').click()
  const bank = await api<Schema<'InterviewResponse'>>('/interview')
  const practice = bank.questions.find((item) => item.established)!
  const interview = page.locator('.interview-card').filter({ has: page.getByRole('heading', { name: practice.question, exact: true }) })
  await interview.getByRole('button', { name: 'Reveal answer' }).click()
  await expect(interview.getByRole('button', { name: 'Hide answer' })).toBeVisible()
  const rate = interview.getByRole('button', { name: 'Rate 3 out of 5' })
  await rate.click()
  await expect(rate).toHaveAttribute('aria-pressed', 'true')
  const rated = await api<Schema<'InterviewResponse'>>('/interview')
  expect(rated.questions.find((item) => item.id === practice.id)?.last_rating).toBe(3)

  await nav(page, 'Export').click()
  await page.getByRole('button', { name: /Saved answers/ }).click()
  const markdownReady = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download export' }).click()
  const markdown = await markdownReady
  expect(markdown.suggestedFilename()).toBe(`${repoId}-saved_answers.md`)
  const contents = readFileSync((await markdown.path())!, 'utf8')
  expect(contents).toContain(question)
  const lines = citation.start_line === citation.end_line ? citation.start_line : `${citation.start_line}-${citation.end_line}`
  expect(contents).toContain(`${citation.path}:${lines}@${citation.commit}`)
  await page.getByRole('combobox', { name: 'Format' }).selectOption('json')
  const jsonReady = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download export' }).click()
  const json = await jsonReady
  expect(json.suggestedFilename()).toBe(`${repoId}-saved_answers.json`)
  const jsonExport = JSON.parse(readFileSync((await json.path())!, 'utf8')) as Schema<'SavedAnswersExport'>
  expect(jsonExport).toMatchObject({
    kind: 'saved_answers',
    repo_id: repoId,
  })
  const saved = jsonExport.payload.find((item) => item.question === question)
  expect(saved?.answer.citations).toContainEqual(citation)

  await page.getByRole('button', { name: /Normalized index/ }).click()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download export' }).click()
  const exported = await downloadPromise
  expect(exported.suggestedFilename()).toMatch(/normalized\.json$/)
  expect(JSON.parse(readFileSync((await exported.path())!, 'utf8'))).toMatchObject({ kind: 'normalized', repo_id: repoId })

  await nav(page, 'Settings').click()
  await provider.selectOption('')
  const cleared = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/settings' && response.request().method() === 'PUT')
  await page.getByRole('button', { name: 'Save settings' }).click()
  expect(await (await cleared).json()).toMatchObject({ ai: { provider: null } })
  await expect(page.getByText('Settings saved')).toBeVisible()

  expect(failures).toEqual([])
  expect(pageErrors).toEqual([])
})

test('renders repository HTML as inert text and preserves local files after removal', async ({ page }) => {
  test.setTimeout(60_000)
  const sourcePath = mkdtempSync(path.join(E2E_ROOT, 'repository-markup-'))
  const name = path.basename(sourcePath)
  const readmeMarkup = `<script>document.body.dataset.repositoryMarkup = 'script'</script> <img data-repository-img src="/fixture-missing.png" onerror="document.body.dataset.repositoryMarkup = 'image'">`
  const docMarkup = `<script>document.body.dataset.repositoryMarkup = 'docstring'</script> <b data-repository-bold>Docstring markup</b>`
  const readmePath = path.join(sourcePath, 'README.md')
  const sourceFile = path.join(sourcePath, 'documentation.py')
  const readme = `# Documentation fixture\n\nRepository markup ${readmeMarkup}\n\n${'README content.\n'.repeat(120)}`
  const code = `def describe_fixture():\n    """Documentation ${docMarkup}"""\n    return 1\n\ndef f():\n    return 2\n\nemoji_case = ("😀🔧", f())\n`
  writeFileSync(readmePath, readme)
  writeFileSync(sourceFile, code)

  await page.goto('/?token=' + encodeURIComponent(E2E_TOKEN))
  await page.getByRole('button', { name: 'Local path' }).click()
  await page.getByRole('textbox', { name: 'Local path' }).fill(sourcePath)
  await page.getByRole('button', { name: 'Import repository' }).click()
  const card = page.getByRole('listitem').filter({ has: page.getByRole('link', { name, exact: true }) })
  await expect(card.getByText('ready', { exact: true })).toBeVisible()
  // Pass the README prose through untrimmed to exercise the UI even if the server
  // has already stripped tags while building its deterministic summary.
  await page.route('**/api/repos/*/overview?ai=false', async (route) => {
    const response = await route.fetch()
    const overview = await response.json() as Schema<'OverviewResponse'>
    overview.extracted.description = 'Repository markup ' + readmeMarkup
    await route.fulfill({ response, json: overview })
  })
  await card.getByRole('link', { name, exact: true }).click()
  const main = page.getByRole('main')
  await expect(main.getByText('Repository markup ' + readmeMarkup, { exact: true })).toBeVisible()
  await expect(main.locator('script, [data-repository-img]')).toHaveCount(0)

  await page.getByRole('list', { name: 'Repository file tree' }).getByRole('button', { name: 'README.md', exact: true }).click()
  await expect(page.locator('.cm-content')).toContainText(readmeMarkup)
  const editorScroll = page.locator('.cm-scroller')
  expect(await editorScroll.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true)
  expect(await main.evaluate((el) => el.scrollHeight)).toBe(await main.evaluate((el) => el.clientHeight))
  await expect(main.locator('script, [data-repository-img]')).toHaveCount(0)

  await page.getByRole('list', { name: 'Repository file tree' }).getByRole('button', { name: 'documentation.py', exact: true }).click()
  const codeEditor = page.getByRole('textbox', { name: 'Source code' })
  await expect(codeEditor).toContainText('emoji_case')
  await codeEditor.press('Control+End')
  await codeEditor.press('ArrowUp')
  await codeEditor.press('End')
  for (let offset = 0; offset < 'f())'.length; offset++) await codeEditor.press('ArrowLeft')
  const definition = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/definition'))
  await codeEditor.press('F12')
  const result = await definition
  expect(result.ok()).toBe(true)
  expect(new URL(result.url()).searchParams.get('col')).toBe(String(Array.from('emoji_case = ("😀🔧", ').length))
  expect((await result.json() as Schema<'DefinitionResponse'>).token).toBe('f')

  await page.keyboard.press('Control+k')
  await page.getByRole('combobox', { name: 'Find a page, file, symbol, or repository' }).fill('describe_fixture')
  await page.getByRole('option', { name: /describe_fixture/ }).click()
  const details = page.getByRole('complementary', { name: 'Symbol details' })
  await expect(details.getByText('Documentation ' + docMarkup, { exact: true })).toBeVisible()
  await expect(details.locator('script, [data-repository-bold]')).toHaveCount(0)
  expect(await page.locator('body').getAttribute('data-repository-markup')).toBeNull()

  await nav(page, 'Settings').click()
  await page.getByRole('button', { name: 'Remove repository' }).click()
  const confirm = page.getByRole('alertdialog', { name: `Remove ${name}?` })
  await confirm.getByRole('button', { name: 'Remove repository' }).click()
  await expect(page.getByRole('heading', { name: 'Repositories', exact: true, level: 1 })).toBeVisible()
  await expect(card).toHaveCount(0)
  expect(readFileSync(readmePath, 'utf8')).toBe(readme)
  expect(readFileSync(sourceFile, 'utf8')).toBe(code)
})
