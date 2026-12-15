import { Toast } from '@base-ui/react/toast'
import { ServerUnreachableError } from '@/api/reachability'

export const requestToasts = Toast.createToastManager()

export function reportRequestFailure(error: Error) {
  if (error instanceof ServerUnreachableError) return
  requestToasts.add({ id: error.message, title: 'Request failed', description: error.message, type: 'error' })
}
