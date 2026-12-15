import { useQueryClient } from '@tanstack/react-query'
import { CircleAlert } from 'lucide-react'
import { useEffect, useState, useSyncExternalStore } from 'react'

import { isServerUnreachable, ServerUnreachableError, subscribeToReachability } from '@/api/reachability'

export function ServerBanner() {
  const unreachable = useSyncExternalStore(subscribeToReachability, isServerUnreachable)
  const [retrying, setRetrying] = useState(false)
  const client = useQueryClient()
  useEffect(() => {
    if (!unreachable) void client.refetchQueries({
      type: 'active', predicate: (query) => query.state.error instanceof ServerUnreachableError,
    }, { cancelRefetch: false })
  }, [client, unreachable])
  if (!unreachable) return null
  return <div className="server-banner" role="alert">
    <CircleAlert size={18} />
    <div><strong>Server unreachable</strong><p>Start CodeAtlas or check your connection. Previously loaded data may be out of date.</p></div>
    <button className="btn" disabled={retrying} onClick={async () => {
      setRetrying(true)
      try {
        await client.refetchQueries({ type: 'active' })
      } finally {
        setRetrying(false)
      }
    }}>{retrying ? 'Reconnecting…' : 'Retry connection'}</button>
  </div>
}
