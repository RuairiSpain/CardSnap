/** Translate API errors client-side via `errors.<code>` (API §0.5, NFR-9). */
import { isApiError } from '../api/client'

export interface Translator {
  t: (key: string, params?: Record<string, unknown>) => string
  te: (key: string) => boolean
}

export function errorCode(error: unknown): string {
  if (isApiError(error)) {
    return error.code
  }
  if (error instanceof Error && /^[a-z_]+$/.test(error.message)) {
    return error.message
  }
  return 'unknown'
}

export function errorParams(error: unknown): Record<string, unknown> {
  if (!isApiError(error)) {
    return {}
  }
  const params: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(error.details)) {
    if (typeof value === 'string' || typeof value === 'number') {
      params[key] = value
    } else if (Array.isArray(value)) {
      params[key] = value.join(', ')
    }
  }
  return params
}

export function errorMessage(error: unknown, tr: Translator): string {
  const code = errorCode(error)
  const key = tr.te(`errors.${code}`) ? `errors.${code}` : 'errors.unknown'
  return tr.t(key, errorParams(error))
}

export function errorRequestId(error: unknown): string | null {
  return isApiError(error) ? error.requestId : null
}
