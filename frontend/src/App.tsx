import { useQuery } from '@tanstack/react-query'

import { api, unwrap } from '@/api/client'
import type { RepoSummary } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'

const STATUS_VARIANT: Record<RepoSummary['status'], 'default' | 'secondary' | 'destructive'> = {
  ready: 'default',
  indexing: 'secondary',
  new: 'secondary',
  error: 'destructive',
}

function RepoList() {
  const repos = useQuery({
    queryKey: ['repos'],
    queryFn: async () => unwrap(await api.GET('/api/repos')),
  })

  if (repos.isPending) {
    return (
      <div className="space-y-3" aria-busy="true">
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-20 w-full" />
      </div>
    )
  }
  if (repos.isError) {
    return (
      <p role="alert" className="text-sm text-destructive">
        {repos.error.message}
      </p>
    )
  }
  if (repos.data.length === 0) {
    return <p className="text-sm text-muted-foreground">No repositories imported yet.</p>
  }
  return (
    <ul className="space-y-3">
      {repos.data.map((repo) => (
        <li key={repo.id}>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                {repo.name}
                <Badge variant={STATUS_VARIANT[repo.status]}>{repo.status}</Badge>
              </CardTitle>
              <CardDescription className="font-mono text-xs">{repo.source}</CardDescription>
            </CardHeader>
            {repo.error ? (
              <CardContent className="text-sm text-destructive">{repo.error}</CardContent>
            ) : null}
          </Card>
        </li>
      ))}
    </ul>
  )
}

export default function App() {
  return (
    <main className="mx-auto max-w-3xl p-8">
      <header className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">CodeAtlas</h1>
        <p className="text-sm text-muted-foreground">Repositories</p>
      </header>
      <RepoList />
    </main>
  )
}
