import { Toast } from '@base-ui/react/toast'
import { useQueryClient } from '@tanstack/react-query'
import { CircleAlert, X } from 'lucide-react'
import { useEffect } from 'react'

import { reportRequestFailure } from './request-errors'

export function RequestToasts() {
  const { toasts } = Toast.useToastManager()
  const client = useQueryClient()
  useEffect(() => {
    const queries = client.getQueryCache().subscribe((event) => {
      if (event.type === 'updated' && event.action.type === 'error') reportRequestFailure(event.action.error)
    })
    const mutations = client.getMutationCache().subscribe((event) => {
      if (event.type === 'updated' && event.action.type === 'error') reportRequestFailure(event.action.error)
    })
    return () => { queries(); mutations() }
  }, [client])
  return <Toast.Portal><Toast.Viewport className="request-toasts" aria-label="Request notifications">
    {toasts.map((toast) => <Toast.Root className="request-toast" key={toast.id} toast={toast}>
      <CircleAlert size={17} aria-hidden />
      <Toast.Content><Toast.Title /><Toast.Description /></Toast.Content>
      <Toast.Close className="icon-btn" aria-label="Dismiss notification"><X size={16} /></Toast.Close>
    </Toast.Root>)}
  </Toast.Viewport></Toast.Portal>
}
