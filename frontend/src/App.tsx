import { Dialog } from '@base-ui/react/dialog'
import { Toast } from '@base-ui/react/toast'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft, ArrowRight, AudioLines, Braces, ChevronDown, ChevronRight, Code2, Command, FileCode2, Folder,
  FolderGit2, GitBranch, Moon, PanelLeft, PanelRight, Search, Settings2, Sun, X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'

import type { RepoDetail, Schema } from '@/api/types'
import { Ask, Settings } from '@/features/ai'
import { useRepoAi } from '@/features/consent'
import { GraphDetails, GraphPage } from '@/features/graphs'
import type { GraphSelection } from '@/features/graph-data'
import { ExportPage, GitInsights, Impact } from '@/features/insights'
import { Interview, Learn } from '@/features/learning'
import { flattenTree, href, pages, readRoute } from '@/features/navigation'
import type { Route } from '@/features/navigation'
import { Overview } from '@/features/overview'
import { Dashboard, Status } from '@/features/repositories'
import { requestToasts } from '@/features/request-errors'
import { RequestToasts } from '@/features/request-toasts'
import { SearchPage } from '@/features/search'
import { SemanticIndexingStatus } from '@/features/semantic-notice'
import { useSemanticIndexing } from '@/features/semantic-state'
import { ServerBanner } from '@/features/server-banner'
import { References, Source, SourceContext, SymbolDetails } from '@/features/source'
import { Notice, QueryState } from '@/features/ui'
import { basename } from '@/features/common'
import type { OpenSource } from '@/features/common'
import { repoQuery, reposQuery, symbolsQuery, treeQuery } from '@/features/queries'

type Context = 'outline' | 'explain' | { references: number } | { symbol: number } | { graph: GraphSelection }
type PaletteItem = { id: string; label: string; detail?: string; group: 'Pages' | 'Files' | 'Symbols' | 'Repositories'; icon: typeof Code2; run: () => void }

function navigate(route: Route) {
  window.location.hash = href(route)
}

function Logo() {
  return <a className="brand" href={href({})}><span className="brand-mark"><AudioLines size={21} strokeWidth={2.4} /></span><h2>CodeAtlas</h2></a>
}

function Explorer({ node, active, open, depth = 0 }: { node: Schema<'TreeNode'>; active?: string; open: OpenSource; depth?: number }) {
  const [toggle, setToggle] = useState<{ active?: string; expanded: boolean }>()
  const onActivePath = !!active?.startsWith(node.path + '/')
  const expanded = toggle && (!onActivePath || toggle.active === active) ? toggle.expanded : depth === 0 || onActivePath
  const style = { '--depth': depth } as CSSProperties
  if (node.kind === 'dir') return <li><button className="tree-row" style={style} aria-expanded={expanded} onClick={() => setToggle({ active, expanded: !expanded })} title={node.path}>
    {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}<Folder size={14} /><span>{node.name}</span>
  </button>{expanded && <ul>{node.children?.map((child) => <Explorer key={child.path} node={child} active={active} open={open} depth={depth + 1} />)}</ul>}</li>
  return <li><button className={'tree-row tree-file' + (active === node.path ? ' active' : '')} style={style} aria-current={active === node.path ? 'location' : undefined}
    disabled={node.kind === 'symlink'} title={node.skip_reason ?? node.symlink_target ?? node.path} onClick={() => open({ path: node.path })}><FileCode2 size={14} /><span>{node.name}</span></button></li>
}

function SideBar({ route, repo, openSource, openPalette }: { route: Route; repo?: RepoDetail; openSource: OpenSource; openPalette: () => void }) {
  const repos = useQuery(reposQuery)
  const id = route.repo ?? ''
  const indexed = repo?.status === 'ready' || !!repo?.stats
  const tree = useQuery({ ...treeQuery(id), enabled: !!id && indexed })
  return <aside className="sidebar" aria-label="CodeAtlas sidebar">
    <div className="sidebar-head"><Logo /><button className="icon-btn" title="Command palette (Ctrl+K)" aria-label="Open command palette" onClick={openPalette}><Command size={16} /></button></div>
    <div className="sidebar-scroll">
      {id ? <>
        <a href={href({})} className="all-repos"><ArrowLeft size={14} /> All repositories</a>
        <div className="repo-picker"><span className="picker-icon"><FolderGit2 size={17} /></span><select aria-label="Switch repository" value={id} onChange={(event) => navigate({ repo: event.target.value })}>
          {!(repos.data ?? []).some((item) => item.id === id) && <option value={id}>{repo?.name ?? id}</option>}
          {repos.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></div>
        <nav aria-label="Repository pages" className="sidebar-nav">
          <div className="nav-label">Workspace</div>
          {pages.map((page) => <a key={page.id} className={route.page === page.id ? 'active' : ''} aria-current={route.page === page.id ? 'page' : undefined} title={'G then ' + page.shortcut.toUpperCase()}
            href={href({ repo: id, page: page.id })}><page.icon size={16} /><span>{page.label}</span>{page.id === 'git' && repo?.capabilities.git === false && <small>unavailable</small>}</a>)}
        </nav>
        <div className="explorer"><div className="nav-label">Explorer</div>
          {indexed ? <QueryState query={tree}>{tree.data?.children?.length ? <ul aria-label="Repository file tree">{tree.data.children.map((node) => <Explorer key={node.path} node={node} active={route.source?.path} open={openSource} />)}</ul> : <p className="muted subheading">No files in this index.</p>}</QueryState> : <p className="muted subheading">Index files to browse source.</p>}
        </div>
      </> : <>
        <nav aria-label="Main navigation" className="sidebar-nav root-nav"><div className="nav-label">Workspace</div><a className={!route.page ? 'active' : ''} aria-current={!route.page ? 'page' : undefined} href={href({})}><FolderGit2 size={17} /> Repositories</a><a className={route.page === 'settings' ? 'active' : ''} aria-current={route.page === 'settings' ? 'page' : undefined} href={href({ page: 'settings' })}><Settings2 size={17} /> Settings</a></nav>
        {repos.data && repos.data.length > 0 && <nav className="sidebar-nav sidebar-repos" aria-label="Recent repositories"><div className="nav-label">Recent repositories</div>{repos.data.slice(0, 6).map((item) => <a key={item.id} aria-label={'Open ' + item.name + ' from recent repositories'} href={href({ repo: item.id })}><Folder size={15} /><span className="repo-name">{item.name}</span><span className={'tiny-dot ' + item.status} title={item.status} /></a>)}</nav>}
      </>}
    </div>
    <div className="sidebar-footer"><span className="tiny-dot ready" /> <span>Local workspace</span><kbd title="Command palette">Ctrl K</kbd></div>
  </aside>
}

function Palette({ repo, visible, setVisible, open, inspect }: { repo?: RepoDetail; visible: boolean; setVisible: (visible: boolean) => void; open: OpenSource; inspect: (id: number) => void }) {
  const [input, setInput] = useState('')
  const [cursor, setCursor] = useState(0)
  const q = input.trim().toLowerCase()
  const repos = useQuery(reposQuery)
  const id = repo?.id ?? ''
  const isIndexed = repo?.status === 'ready' || !!repo?.stats
  const tree = useQuery({ ...treeQuery(id), enabled: visible && !!id && isIndexed })
  const symbols = useQuery({ ...symbolsQuery(id, input.trim(), 30), enabled: visible && !!id && isIndexed })
  const items: PaletteItem[] = []
  const match = (value: string) => value.toLowerCase().includes(q)
  function add(item: PaletteItem, include = true) {
    if (include) items.push(item)
  }
  if (!id || q) add({ id: 'repositories', label: 'Repositories', icon: FolderGit2, group: 'Pages', run: () => navigate({}) }, match('Repositories import'))
  for (const page of pages) {
    if (id || page.id === 'settings') add({ id: page.id, label: page.label, detail: 'G ' + page.shortcut.toUpperCase(), icon: page.icon, group: 'Pages', run: () => navigate({ repo: id || undefined, page: page.id }) }, match(page.label))
  }
  for (const file of flattenTree(tree.data?.children ?? []).filter((entry) => entry.kind === 'file' && match(entry.path)).slice(0, q ? 35 : 8)) {
    add({ id: 'file:' + file.path, label: basename(file.path), detail: file.path, icon: FileCode2, group: 'Files', run: () => open({ path: file.path }) })
  }
  for (const symbol of (symbols.data?.items ?? []).slice(0, q ? 30 : 6)) {
    add({ id: 'symbol:' + symbol.id, label: symbol.name, detail: symbol.qualified_name, icon: Braces, group: 'Symbols', run: () => inspect(symbol.id) })
  }
  for (const item of repos.data ?? []) {
    add({ id: 'repo:' + item.id, label: item.name, detail: item.source, icon: FolderGit2, group: 'Repositories', run: () => navigate({ repo: item.id }) }, match(item.name) && item.id !== id)
  }
  const active = Math.min(cursor, items.length - 1)
  useEffect(() => {
    if (visible && active >= 0) document.getElementById('palette-result-' + active)?.scrollIntoView?.({ block: 'nearest' })
  }, [active, visible])
  function close(value: boolean) {
    setVisible(value)
    if (!value) { setInput(''); setCursor(0) }
  }
  function choose(item: PaletteItem) {
    close(false)
    item.run()
  }
  return <Dialog.Root open={visible} onOpenChange={close}><Dialog.Portal><Dialog.Backdrop className="dialog-backdrop" /><Dialog.Popup className="palette">
    <Dialog.Title className="sr-only">Command palette</Dialog.Title>
    <Dialog.Description className="sr-only">Find a page, file, symbol, or repository.</Dialog.Description>
    <div className="palette-input"><Search size={20} /><input role="combobox" aria-label="Find a page, file, symbol, or repository" aria-autocomplete="list" aria-expanded="true" aria-controls="palette-results"
      aria-activedescendant={active >= 0 ? 'palette-result-' + active : undefined} placeholder="Find a page, file, or symbol…" value={input} onChange={(event) => { setInput(event.target.value); setCursor(0) }}
      onKeyDown={(event) => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault()
          const next = event.key === 'ArrowDown' ? active + 1 : active - 1
          if (items.length) setCursor((next + items.length) % items.length)
        }
        if (event.key === 'Enter' && items[active]) { event.preventDefault(); choose(items[active]) }
      }} /><Dialog.Close className="icon-btn" aria-label="Close palette"><X size={17} /></Dialog.Close></div>
    {/* A custom listbox keeps commands and metadata in the same focusable result list. */}
    {/* oxlint-disable jsx-a11y/prefer-tag-over-role */}
    <div className="palette-results" id="palette-results" role="listbox" aria-label="Matches">{items.map((item, index) => <div key={item.id}>
      {index === 0 || items[index - 1]?.group !== item.group ? <div className="nav-label" aria-hidden>{item.group}</div> : null}
      <button type="button" role="option" tabIndex={-1} aria-selected={index === active} id={'palette-result-' + index} onMouseMove={() => setCursor(index)} onClick={() => choose(item)}><item.icon size={16} /><span>{item.label}<small>{item.detail}</small></span>{index === active && <ArrowRight size={15} />}</button>
    </div>)}{items.length === 0 && <p className="empty">{symbols.isFetching ? 'Searching symbols…' : 'No matches.'}</p>}</div>
    {/* oxlint-enable jsx-a11y/prefer-tag-over-role */}
    <footer className="palette-footer"><span><kbd>↑</kbd><kbd>↓</kbd> Navigate</span><span><kbd>Enter</kbd> Open</span><span><kbd>Esc</kbd> Close</span></footer>
  </Dialog.Popup></Dialog.Portal></Dialog.Root>
}

function ResizeHandle({ side, width, resize }: { side: 'left' | 'right'; width: number; resize: (width: number) => void }) {
  const min = side === 'left' ? 172 : 220
  const max = side === 'left' ? 380 : 510
  const clamp = (value: number) => resize(Math.max(min, Math.min(max, value)))
  // A focusable separator is an interactive window splitter.
  // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex
  return <hr className={'resize-handle ' + side} aria-label={side === 'left' ? 'Resize sidebar' : 'Resize context panel'} aria-orientation="vertical" tabIndex={0}
    aria-valuemin={min} aria-valuemax={max} aria-valuenow={width}
    onPointerDown={(event) => {
      const start = event.clientX
      const handle = event.currentTarget
      handle.setPointerCapture(event.pointerId)
      const move = (pointer: PointerEvent) => clamp(width + (pointer.clientX - start) * (side === 'left' ? 1 : -1))
      const stop = () => { handle.removeEventListener('pointermove', move); handle.removeEventListener('pointerup', stop); handle.removeEventListener('lostpointercapture', stop) }
      handle.addEventListener('pointermove', move)
      handle.addEventListener('pointerup', stop)
      handle.addEventListener('lostpointercapture', stop)
    }}
    onKeyDown={(event) => {
      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault()
        clamp(width + (event.key === 'ArrowLeft' ? -16 : 16) * (side === 'left' ? 1 : -1))
      }
      if (event.key === 'Home' || event.key === 'End') { event.preventDefault(); clamp(event.key === 'Home' ? min : max) }
    }} />
}

function tabKey(route: Route) {
  return (route.page ?? 'overview') + (route.page === 'source' && route.source ? ':' + route.source.path : '')
}

function Workspace() {
  const [route, setRoute] = useState(readRoute)
  const [light, setLight] = useState(() => localStorage.getItem('codeatlas.theme') === 'light')
  const [palette, setPalette] = useState(false)
  const [leftOpen, setLeftOpen] = useState(true)
  const [context, setContext] = useState<Context | null>(null)
  const [leftWidth, setLeftWidth] = useState(228)
  const [rightWidth, setRightWidth] = useState(310)
  const [tabsByRepo, setTabs] = useState<Record<string, Route[]>>(() => {
    if (!route.repo) return {}
    const overview: Route = { repo: route.repo, page: 'overview' }
    return { [route.repo]: route.page === 'overview' ? [route] : [overview, route] }
  })
  const id = route.repo ?? ''
  const page = route.page
  useQuery({ ...reposQuery, refetchInterval: 15_000, refetchOnWindowFocus: true })
  const repo = useQuery({ ...repoQuery(id), enabled: !!id })
  const tabs = id ? tabsByRepo[id] ?? [] : []

  useEffect(() => {
    const onRoute = () => {
      const next = readRoute()
      setRoute(next)
      if (next.repo !== id || (next.page !== page && next.page !== 'source')) setContext(null)
      if (!next.repo) return
      const key = tabKey(next)
      const repoId = next.repo
      setTabs((previous) => {
        const items = previous[repoId] ?? [{ repo: repoId, page: 'overview' }]
        return { ...previous, [repoId]: items.some((item) => tabKey(item) === key) ? items.map((item) => tabKey(item) === key ? next : item) : [...items, next] }
      })
    }
    window.addEventListener('hashchange', onRoute)
    return () => window.removeEventListener('hashchange', onRoute)
  }, [id, page])
  useEffect(() => {
    document.documentElement.dataset.theme = light ? 'light' : 'dark'
    localStorage.setItem('codeatlas.theme', light ? 'light' : 'dark')
  }, [light])
  useEffect(() => {
    let prefix = 0
    const shortcuts = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || event.repeat) return
      const editing = event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable]')
      const inDialog = event.target instanceof Element && event.target.closest('[role="dialog"], [role="alertdialog"]')
      if (inDialog && !palette) { prefix = 0; return }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        prefix = 0
        setPalette((open) => !open)
        return
      }
      if (event.key === 'Escape' && !palette) { prefix = 0; setContext(null); return }
      if (editing || palette || !id || event.ctrlKey || event.metaKey || event.altKey) { prefix = 0; return }
      const key = event.key.toLowerCase()
      if (Date.now() - prefix < 1100) {
        prefix = 0
        const next = pages.find((item) => item.shortcut === key)
        if (next) { event.preventDefault(); navigate({ repo: id, page: next.id }); return }
      }
      if (key === 'g') prefix = Date.now()
    }
    window.addEventListener('keydown', shortcuts)
    return () => window.removeEventListener('keydown', shortcuts)
  }, [id, palette])

  const openSource: OpenSource = (source) => {
    setContext((previous) => previous === 'explain' ? 'outline' : previous)
    navigate({ repo: id, page: 'source', source })
  }
  const inspect = (symbol: number) => setContext({ symbol })
  const showReferences = (references: number) => setContext({ references })
  const showGraph = (graph: GraphSelection) => setContext({ graph })
  const showImpact = (target: string) => { setContext(null); navigate({ repo: id, page: 'impact', target }) }
  const repoData = repo.data
  const ai = useRepoAi(repoData)
  const semantic = useSemanticIndexing(repoData)
  const current = page ? pages.find((item) => item.id === page) : undefined
  const noIndex = repoData && repoData.status !== 'ready' && !repoData.stats
  const sourceKey = route.source?.path ?? ''
  let panel: ReactNode = null
  let panelTitle = 'Context'
  if (context && repoData) {
    if (context === 'outline' || context === 'explain') {
      panelTitle = context === 'outline' ? 'File outline' : 'File explanation'
      panel = <SourceContext key={sourceKey + context} id={id} location={route.source} view={context} inspect={inspect} open={openSource} consent={ai.granted} />
    } else if ('symbol' in context) {
      panelTitle = 'Symbol details'
      panel = <SymbolDetails key={context.symbol} id={id} symbolId={context.symbol} inspect={inspect} open={openSource} references={showReferences} impact={showImpact} />
    } else if ('references' in context) {
      panelTitle = 'References'
      panel = <References key={context.references} id={id} symbolId={context.references} open={openSource} />
    } else {
      panelTitle = 'Graph details'
      panel = <GraphDetails selection={context.graph} open={openSource} inspect={inspect} impact={showImpact} />
    }
  }

  function openTab(tab: Route) {
    if (tab.page !== page && tab.page !== 'source') setContext(null)
    navigate(tab)
  }
  function closeTab(tab: Route) {
    const key = tabKey(tab)
    const items = tabs.filter((item) => tabKey(item) !== key)
    setTabs({ ...tabsByRepo, [id]: items })
    if (tabKey(route) === key) openTab(items.at(-1) ?? { repo: id, page: 'overview' })
  }

  function workspace() {
    if (!repoData) return null
    if (noIndex && page !== 'overview' && page !== 'settings' && page !== 'git') return <div className="page-content"><h1>{current?.label}</h1><Notice>Index this repository to open {current?.label}. <a className="text-link" href={href({ repo: id })}>View indexing status</a></Notice></div>
    switch (page) {
      case 'source': return <Source key={sourceKey} id={id} location={route.source} open={openSource} showPanel={setContext} openPalette={() => setPalette(true)} />
      case 'dependencies':
      case 'calls':
      case 'architecture': return <GraphPage key={page + (route.target ?? '')} id={id} kind={page} ai={ai} select={showGraph} open={openSource} inspect={inspect} initialFocus={route.target} />
      case 'search':
      case 'ask': return null
      case 'impact': return <Impact key={route.target ?? ''} id={id} initialTarget={route.target} open={openSource} inspect={inspect} select={showGraph} />
      case 'git': return <GitInsights repo={repoData} open={openSource} />
      case 'learn': return <Learn key={JSON.stringify([route.stage, ai.provider, ai.model])} repo={repoData} consent={ai.granted} initialStage={route.stage} open={openSource} inspect={inspect} />
      case 'interview': return <Interview key={JSON.stringify([ai.provider, ai.model])} repo={repoData} consent={ai.granted} open={openSource} />
      case 'export': return <ExportPage repo={repoData} />
      case 'settings': return <Settings repo={repoData} light={light} setLight={setLight} />
      default: return <Overview repo={repoData} semantic={semantic} open={openSource} />
    }
  }

  return <div className={'app-shell' + (leftOpen ? '' : ' left-closed') + (panel ? ' has-context' : '')} style={{ '--left-width': leftWidth + 'px', '--right-width': rightWidth + 'px' } as CSSProperties}>
    {leftOpen && <div className="sidebar-slot"><SideBar key={id} route={route} repo={repoData} openSource={openSource} openPalette={() => setPalette(true)} /><ResizeHandle side="left" width={leftWidth} resize={setLeftWidth} /></div>}
    <div className="workbench">
      <header className="topbar">
        <div className="topbar-path">
          <button className="icon-btn" title="Toggle sidebar" aria-label="Toggle sidebar" aria-pressed={leftOpen} onClick={() => setLeftOpen(!leftOpen)}><PanelLeft size={17} /></button>
          <a href={href({})}>Workspace</a><ChevronRight size={13} /><span>{id ? repoData?.name ?? id : page === 'settings' ? 'Settings' : 'Repositories'}</span>
          {id && current && <><ChevronRight size={13} /><strong>{current.label}</strong></>}
        </div>
        <div className="topbar-actions">
          <button className="palette-trigger" onClick={() => setPalette(true)}><Search size={15} /><span>Go to anything…</span><kbd>Ctrl K</kbd></button>
          <button className="icon-btn" aria-label={light ? 'Use dark theme' : 'Use light theme'} title={light ? 'Use dark theme' : 'Use light theme'} onClick={() => setLight(!light)}>{light ? <Moon size={17} /> : <Sun size={17} />}</button>
          {id && <button className="icon-btn" aria-label="Toggle context panel" title="Toggle context panel" aria-pressed={Boolean(panel)} onClick={() => setContext(panel ? null : 'outline')}><PanelRight size={17} /></button>}
        </div>
      </header>
      <ServerBanner />
      {id && <nav className="tabbar" aria-label="Open workspace tabs">{tabs.map((tab) => {
        const item = pages.find((candidate) => candidate.id === tab.page) ?? pages[0]
        const selected = tabKey(tab) === tabKey(route)
        return <div key={tabKey(tab)} className={'work-tab' + (selected ? ' active' : '')}><a aria-current={selected ? 'page' : undefined}
          href={href(tab)} onClick={(event) => { if (!(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) { event.preventDefault(); openTab(tab) } }} title={tab.source?.path ?? item.label}><item.icon size={15} /> <span>{tab.source ? basename(tab.source.path) : item.label}</span></a>
          {tabs.length > 1 && <button className="icon-btn mini" aria-label={'Close ' + (tab.source ? basename(tab.source.path) : item.label) + ' tab'} onClick={() => closeTab(tab)}><X size={13} /></button>}</div>
      })}</nav>}
      <div className="work-area">
        {id ? <main id="main-content" className="workspace-content"><QueryState query={repo}><div key={id} className={page === 'source' ? 'fill-page' : 'workspace-page'}>
          {workspace()}
          {!noIndex && repoData && (page === 'search' || tabs.some((tab) => tab.page === 'search')) && <div hidden={page !== 'search'}><SearchPage repo={repoData} semantic={semantic} open={openSource} inspect={inspect} /></div>}
          {!noIndex && repoData && (page === 'ask' || tabs.some((tab) => tab.page === 'ask')) && <div hidden={page !== 'ask'}><Ask repo={repoData} semantic={semantic} open={openSource} /></div>}
        </div></QueryState></main> :
          page === 'settings' ? <main id="main-content" className="workspace-content"><Settings light={light} setLight={setLight} /></main> : <Dashboard openPalette={() => setPalette(true)} />}
        {panel && <aside className="context-panel" aria-label={panelTitle}><ResizeHandle side="right" width={rightWidth} resize={setRightWidth} />
          <div className="context-head"><h2>{panelTitle}</h2><button className="icon-btn" aria-label="Close context panel" onClick={() => setContext(null)}><X size={16} /></button></div>
          <div className="context-content" key={panelTitle}>{panel}</div>
        </aside>}
      </div>
      <footer className="statusbar"><div>{repoData ? <><GitBranch size={13} /><span>{repoData.branch ?? repoData.default_branch ?? 'Local directory'}</span><Status status={repoData.status} />{semantic && <SemanticIndexingStatus state={semantic} />}</> : <><span className="tiny-dot ready" /> Read-only repository analysis</>}</div><div>{repoData?.head_commit && <code>{repoData.head_commit.slice(0, 8)}</code>}{import.meta.env.DEV && import.meta.env.VITE_USE_MOCKS === '1' && <span className="mock-label">Mock data</span>}<span>CodeAtlas</span></div></footer>
    </div>
    <Palette repo={repoData} visible={palette} setVisible={setPalette} open={openSource} inspect={inspect} />
  </div>
}

export default function App() {
  return <Toast.Provider toastManager={requestToasts}><RequestToasts /><Workspace /></Toast.Provider>
}
