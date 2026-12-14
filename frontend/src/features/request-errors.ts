import { Toast } from '@base-ui/react/toast'

import { notImplemented } from './common'

export const requestToasts = Toast.createToastManager()

export function reportRequestFailure(error: Error) {
  if (notImplemented(error)) return
  requestToasts.add({ id: error.message, title: 'Request failed', description: error.message, type: 'error' })
}
