import { AlertDialog } from '@base-ui/react/alert-dialog'
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDownToLine, ArrowRight, ArrowUpRight, BookOpen, CircleDot, Command, FolderGit2, FolderOpen, GitBranch, Globe2, HardDrive, Plus, RefreshCw, Terminal, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { ApiError, api, unwrap } from '@/api/client'
import { streamEvents } from '@/api/sse'
import type { Job, JobEvent, RepoSummary, Schema } from '@/api/types'
import { href, readRoute } from './navigation'
import { formatNumber, repoParams } from "./common"
import { jobQuery, repoQuery, reposQuery, useRefresh } from "./queries"
import { reportRequestFailure } from './request-errors'
import { LanguageBar, Notice, Pending, QueryState, RequestError } from './ui'

export function JobProgress({ id, repo }: { id: number; repo: string }) {
  const client = useQueryClient()
  const snapshot = useQuery(jobQuery(id))
  const [events, setEvents] = useState<{ current?: string | null; job?: Job; progress?: Job['progress']; errors?: Job['errors']; problem?: string }>({})
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const refetch = () => Promise.all([
      client.invalidateQueries({ queryKey: ['repo', repo] }),
      client.invalidateQueries({ queryKey: ['repos'] }),
      client.invalidateQueries({ queryKey: ['data', repo] }),
    ])
    async function finish(job: Job) {
      setEvents({ job })
      client.setQueryData(['job', id], job)
      await refetch()
    }
    async function watch() {
      if (retry) setEvents({})
      try {
        for await (const event of streamEvents<JobEvent>(`/api/jobs/${id}/events`, { signal: controller.signal })) {
          if (controller.signal.aborted) return
          if (event.type === 'done' || event.type === 'failed') {
            await finish(event.job)
            if (event.type === 'failed' && !controller.signal.aborted) {
              reportRequestFailure(new ApiError(event.problem))
              setEvents((previous) => ({ ...previous, problem: event.problem.detail }))
            }
            return
          }
          // The repository is published before embedding starts; only semantic search waits.
          if (event.type === 'phase' && event.phase === 'embed') void refetch()
          if (event.type === 'file_error') setEvents((prev) => ({ ...prev, errors: [...(prev.errors ?? []), event.error] }))
          else setEvents((prev) => ({ ...prev, progress: event.progress, current: event.type === 'progress' ? event.current_path : null }))
        }
        if (controller.signal.aborted) return
        const job = unwrap(await api.GET('/api/jobs/{job_id}', { params: { path: { job_id: id } }, signal: controller.signal }))
        if (job.status === 'queued' || job.status === 'running') throw new Error('The progress stream disconnected.')
        await finish(job)
      } catch (error) {
        if (!controller.signal.aborted) {
          const failure = error instanceof Error ? error : new Error(String(error))
          reportRequestFailure(failure)
          setEvents((prev) => ({ ...prev, problem: failure.message }))
        }
      }
    }
    void watch()
    return () => controller.abort()
  }, [id, repo, client, retry])

  const job = events.job ?? snapshot.data
  const progress = events.progress ?? job?.progress
  const errors = events.errors ?? job?.errors ?? []
  const running = job == null || job.status === 'running' || job.status === 'queued'
  return <div className="job flow" aria-live="polite">
    <div className="job-summary"><span>{running ? (progress?.phase ?? 'Connecting') : job?.status}</span>{progress?.total != null && <small className="mono">{progress.done} / {progress.total}</small>}</div>
    {running && <progress aria-label="Indexing phase progress" max={progress?.total || 1} value={progress?.total ? progress.done : undefined} />}
    {running && progress?.phase === 'embed' && <small>Semantic search is still indexing. Everything else is ready.</small>}
    {events.current && <small className="mono">{events.current}</small>}
    {(events.problem || job?.error) && <Notice error>{events.problem ?? job?.error}{running && <button className="btn" onClick={() => setRetry(retry + 1)}>Reconnect</button>}</Notice>}
    {errors.length > 0 && <details><summary>{errors.length} indexing {errors.length === 1 ? 'warning' : 'warnings'}</summary><ul className="compact">{errors.map((error, index) => <li key={index}><code>{error.path}</code> · {error.message}</li>)}</ul></details>}
  </div>
}

export function Status({ status }: { status: RepoSummary['status'] }) {
  return <span className={'status ' + status}><i aria-hidden />{status}</span>
}

export function Dashboard({ openPalette }: { openPalette: () => void }) {
  const repos = useQuery(reposQuery)
  const client = useQueryClient()
  const [mode, setMode] = useState<'url' | 'path'>('url')
  const [source, setSource] = useState('')
  const [branch, setBranch] = useState('')
  const [showBranch, setShowBranch] = useState(false)
  const [filter, setFilter] = useState('')
  const [importError, setImportError] = useState('')
  const [recentJobs, setRecentJobs] = useState<Record<string, number>>({})
  const details = useQueries({ queries: (repos.data ?? []).map((repo) => repoQuery(repo.id)) })
  const detailById = new Map(details.map(({ data }) => [data?.id, data] as const))
  const importRepo = useMutation({
    mutationFn: async (body: Schema<'CreateRepoRequest'>) => unwrap(await api.POST('/api/repos', { body })),
    onSuccess: ({ repo, job }) => {
      client.setQueryData<RepoSummary[]>(['repos'], (old = []) => [...old, repo])
      client.setQueryData(['job', job.id], job)
      setRecentJobs((old) => ({ ...old, [repo.id]: job.id }))
      setSource('')
      setBranch('')
      setFilter('')
      void client.invalidateQueries({ queryKey: ['repos'] })
    },
  })
  const rejection = importRepo.error instanceof ApiError ? importRepo.error.problem as Schema<'ImportProblem'> : null
  const filtered = repos.data?.filter((repo) => (repo.name + ' ' + repo.source).toLowerCase().includes(filter.toLowerCase()))
  function submit(event: FormEvent) {
    event.preventDefault()
    const address = source.trim()
    if (!address) return
    const url = mode === 'url' && URL.canParse(address) ? new URL(address) : null
    if (url?.username || url?.password) {
      importRepo.reset()
      setSource('')
      setImportError('Use an HTTPS URL without credentials, or import an existing local clone.')
      return
    }
    setImportError('')
    importRepo.mutate(mode === 'url' ? { url: address, branch: branch.trim() || undefined } : { path: address })
  }

  return <main className="dashboard" id="main-content">
    <div className="dashboard-heading">
      <div className="heading-icon"><FolderGit2 size={25} /></div>
      <h1>Repositories</h1>
      <p>Import a repository to browse its source, trace dependencies, and understand how it fits together.</p>
    </div>
    <section className="import-panel" aria-labelledby="import-heading">
      <div className="import-heading"><div className="import-icon"><ArrowDownToLine size={19} /></div><div><h2 id="import-heading">Import repository</h2><p>Index a remote repository or open a local directory.</p></div></div>
      <div className="import-tabs" aria-label="Import source">
        <button className={mode === 'url' ? 'selected' : ''} aria-pressed={mode === 'url'} onClick={() => { setMode('url'); setSource(''); setImportError(''); importRepo.reset() }}><Globe2 size={15} /> Repository URL</button>
        <button className={mode === 'path' ? 'selected' : ''} aria-pressed={mode === 'path'} onClick={() => { setMode('path'); setSource(''); setImportError(''); importRepo.reset() }}><HardDrive size={15} /> Local path</button>
      </div>
      <form onSubmit={submit} className="import-form">
        <div className="import-input"><span className="input-icon">{mode === 'url' ? <GitBranch size={16} /> : <FolderOpen size={16} />}</span><input aria-label={mode === 'url' ? 'Repository URL' : 'Local path'} placeholder={mode === 'url' ? 'https://github.com/owner/repository' : '/home/you/projects/repository'} value={source} onChange={(event) => setSource(event.target.value)} required autoComplete="off" /></div>
        <button className="btn primary" disabled={importRepo.isPending}><Plus size={16} />{importRepo.isPending ? 'Importing…' : 'Import repository'}<ArrowRight size={15} /></button>
        {mode === 'url' && <div className="import-hint">{showBranch ? <label>Branch <input aria-label="Branch (optional)" placeholder="Default branch" value={branch} onChange={(event) => setBranch(event.target.value)} /></label> : <button className="text-link muted" type="button" onClick={() => setShowBranch(true)}><GitBranch size={13} /> Specify a branch</button>}<small>HTTPS URLs from allowlisted hosts</small></div>}
      </form>
      {importError && <Notice error>{importError}</Notice>}
      {importRepo.error && <Notice error>
        {importRepo.error.message}
        {rejection?.repo_id && <a className="text-link" href={href({ repo: rejection.repo_id })}>Open existing repository <ArrowUpRight size={14} /></a>}
        {rejection?.routes?.map((route) => <div className="import-route" key={route.title}><strong>{route.title}</strong><p>{route.description}</p><code>{route.example}</code></div>)}
      </Notice>}
    </section>
    <section className="repo-section" aria-labelledby="repos-heading">
      <header><div className="section-label"><h2 id="repos-heading">Your repositories</h2>{repos.data && <span className="pill">{repos.data.length}</span>}</div><input className="repo-filter" aria-label="Filter repositories" placeholder="Filter repositories…" value={filter} onChange={(event) => setFilter(event.target.value)} /></header>
      <QueryState query={repos}>
        {filtered?.length === 0 && <div className="empty"><FolderGit2 size={22} /><p>{filter ? 'No repositories match this filter.' : 'No repositories imported yet.'}</p></div>}
        <ul className="repo-grid">{filtered?.map((repo) => {
          const detail = detailById.get(repo.id)
          const job = detail?.active_job_id ?? recentJobs[repo.id]
          return <li className="repo-card" key={repo.id}>
            <div className="repo-card-head"><div className="repo-icon">{repo.source_kind === 'url' ? <FolderGit2 size={19} /> : <Terminal size={19} />}</div><div className="actions"><Status status={repo.status} /><DeleteRepository repo={repo} compact onRemoved={() => setRecentJobs((jobs) => {
              const remaining = { ...jobs }
              delete remaining[repo.id]
              return remaining
            })} /></div></div>
            <h3><a href={href({ repo: repo.id })}>{repo.name}<ArrowUpRight size={16} aria-hidden /></a></h3>
            <p className="mono repo-address" title={repo.source}>{repo.source}</p>
            {repo.error && <p className="repo-error"><CircleDot size={13} /> {repo.error}</p>}
            {detail?.stats && <LanguageBar languages={detail.stats.languages} />}
            {job != null && <JobProgress key={job} id={job} repo={repo.id} />}
            <div className="repo-card-footer"><span><GitBranch size={14} />{repo.branch ?? repo.default_branch ?? (repo.source_kind === 'local' ? 'Local directory' : 'Default branch')}</span>{detail?.stats && <span>{formatNumber(detail.stats.files)} files · {formatNumber(detail.stats.loc)} lines</span>}</div>
          </li>
        })}</ul>
      </QueryState>
    </section>
    <div className="dashboard-footer"><span><BookOpen size={15} /> Read-only indexing</span><button className="text-link muted" onClick={openPalette}><Command size={14} /> Command palette <kbd>Ctrl K</kbd></button></div>
  </main>
}

function DeleteRepository({ repo, compact, onRemoved }: { repo: RepoSummary; compact?: boolean; onRemoved?: () => void }) {
  const client = useQueryClient()
  const [open, setOpen] = useState(false)
  const remove = useMutation({
    mutationFn: async () => {
      const result = await api.DELETE('/api/repos/{repo_id}', { params: { path: repoParams(repo.id) } })
      if (!result.response.ok) unwrap(result)
    },
    onSuccess: async () => {
      await client.cancelQueries({ queryKey: reposQuery.queryKey })
      client.setQueryData<RepoSummary[]>(reposQuery.queryKey, (items) => items?.filter((item) => item.id !== repo.id))
      const repositoryQueries = [['repo', repo.id], ['data', repo.id], ['usage', repo.id]]
      for (const queryKey of repositoryQueries) client.removeQueries({ queryKey })
      onRemoved?.()
      setOpen(false)
      if (readRoute().repo === repo.id) window.location.hash = href({})
      void client.invalidateQueries({ queryKey: reposQuery.queryKey })
    },
  })
  return <AlertDialog.Root open={open} onOpenChange={(next) => {
    if (remove.isPending) return
    if (next) remove.reset()
    setOpen(next)
  }}>
    <AlertDialog.Trigger className={compact ? 'icon-btn' : 'btn danger'} aria-label={compact ? `Remove ${repo.name}` : undefined}
      title={compact ? 'Remove repository' : undefined}><Trash2 size={15} />{!compact && 'Remove repository'}</AlertDialog.Trigger>
    <AlertDialog.Portal><AlertDialog.Backdrop className="dialog-backdrop" /><AlertDialog.Popup className="dialog">
      <AlertDialog.Title>Remove {repo.name}?</AlertDialog.Title>
      <AlertDialog.Description>CodeAtlas will delete its index and saved data. Your local source stays in place.</AlertDialog.Description>
      {remove.error && <RequestError error={remove.error} />}
      <div className="actions"><AlertDialog.Close className="btn" disabled={remove.isPending}>Cancel</AlertDialog.Close><button className="btn danger" onClick={() => remove.mutate()} disabled={remove.isPending}>{remove.isPending ? 'Removing…' : 'Remove repository'}</button></div>
    </AlertDialog.Popup></AlertDialog.Portal>
  </AlertDialog.Root>
}

export function RepositoryActions({ repo }: { repo: RepoSummary }) {
  const refresh = useRefresh(repo.id)
  return <div className="flow">
    <div className="actions"><button className="btn" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw size={15} /> Refresh index</button><DeleteRepository repo={repo} /></div>
    {refresh.error && <RequestError error={refresh.error} />}
    {refresh.isPending && <Pending label="Starting refresh…" />}
  </div>
}
