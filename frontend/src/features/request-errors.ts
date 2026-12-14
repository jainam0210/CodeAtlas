import { Toast } from '@base-ui/react/toast'

export const requestToasts = Toast.createToastManager()

export function reportRequestFailure(error: Error) {
  requestToasts.add({ id: error.message, title: 'Request failed', description: error.message, type: 'error' })
}
