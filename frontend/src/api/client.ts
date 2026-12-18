/** Fetch wrapper for /api/v1 (API.md §0): base URL, auth headers, X-Club-Id, request ids and error envelopes. */
import type { ErrorEnvelope, UploadTicket } from './types'
import { uuid } from '../lib/uuid'

export const PAYMENT_REQUIRED_CODES = [
  'trial_limit_reached',
  'trial_expired',
  'subscription_inactive',
  'monthly_cap_reached',
  'plan_limit_members',
  'plan_limit_courses',
  'plan_feature_unavailable'
]

export interface ApiErrorInit {
  code: string
  status: number
  message?: string
  details?: Record<string, unknown>
  requestId?: string | null
}

export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly details: Record<string, unknown>
  readonly requestId: string | null

  constructor(init: ApiErrorInit) {
    super(init.message ?? init.code)
    this.name = 'ApiError'
    this.code = init.code
    this.status = init.status
    this.details = init.details ?? {}
    this.requestId = init.requestId ?? null
  }

  get isPaymentRequired(): boolean {
    return this.status === 402 || PAYMENT_REQUIRED_CODES.includes(this.code)
  }

  /** Worth retrying later unchanged: network loss, 429 rate_limited and 5xx. */
  get isTransient(): boolean {
    return this.status === 0 || this.status === 429 || this.status >= 500
  }

  /** Seconds from the Retry-After header of a 429 (API.md §0.6), if any. */
  get retryAfter(): number | null {
    const value = Number(this.details.retry_after)
    return Number.isFinite(value) && value > 0 ? value : null
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError
}

export function fallbackCode(status: number): string {
  const map: Record<number, string> = {
    400: 'bad_request',
    401: 'unauthenticated',
    402: 'subscription_inactive',
    403: 'forbidden_role',
    404: 'not_found',
    409: 'conflict',
    413: 'payload_too_large',
    422: 'validation_error',
    429: 'rate_limited',
    503: 'service_unavailable'
  }
  return map[status] ?? 'internal_error'
}

export type QueryValue = string | number | boolean | null | undefined | (string | number)[]

export interface ClientConfig {
  baseUrl: string
  getAuthHeaders: () => Promise<Record<string, string>>
  getClubId: () => string | null
  onError?: (error: ApiError) => void
  fetchImpl?: typeof fetch
}

export interface RequestOptions {
  query?: Record<string, QueryValue>
  body?: unknown
  form?: FormData
  tenant?: boolean
  auth?: boolean
  headers?: Record<string, string>
  responseType?: 'json' | 'blob' | 'text'
  clubId?: string
}

let config: ClientConfig | null = null

export function configureClient(next: ClientConfig): void {
  config = next
}

export function resetClient(): void {
  config = null
}

function requireConfig(): ClientConfig {
  if (!config) {
    throw new Error('API client is not configured')
  }
  return config
}

export function buildUrl(baseUrl: string, path: string, query?: Record<string, QueryValue>): string {
  const base = baseUrl.replace(/\/+$/, '')
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === '') {
      continue
    }
    if (Array.isArray(value)) {
      value.forEach((v) => params.append(key, String(v)))
    } else {
      params.append(key, String(value))
    }
  }
  const qs = params.toString()
  return `${base}/api/v1${path}${qs ? `?${qs}` : ''}`
}

async function parseError(response: Response, sentRequestId: string): Promise<ApiError> {
  const headerId = response.headers.get('x-request-id')
  let envelope: Partial<ErrorEnvelope> | null = null
  try {
    envelope = (await response.json()) as Partial<ErrorEnvelope>
  } catch {
    envelope = null
  }
  const error = envelope?.error
  const details: Record<string, unknown> = { ...(error?.details ?? {}) }
  const retryAfter = response.headers.get('retry-after')
  if (retryAfter && details.retry_after === undefined) {
    details.retry_after = Number(retryAfter)
  }
  return new ApiError({
    code: error?.code ?? fallbackCode(response.status),
    status: response.status,
    message: error?.message,
    details,
    requestId: error?.request_id ?? headerId ?? sentRequestId
  })
}

export async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const cfg = requireConfig()
  const requestId = uuid()
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-Request-Id': requestId,
    ...(options.headers ?? {})
  }
  if (options.auth !== false) {
    Object.assign(headers, await cfg.getAuthHeaders())
  }
  if (options.tenant !== false && options.auth !== false) {
    const clubId = options.clubId ?? cfg.getClubId()
    if (!clubId) {
      const error = new ApiError({ code: 'club_header_required', status: 400, requestId })
      cfg.onError?.(error)
      throw error
    }
    headers['X-Club-Id'] = clubId
  }
  let body: BodyInit | undefined
  if (options.form) {
    body = options.form
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }
  const doFetch = cfg.fetchImpl ?? fetch
  let response: Response
  try {
    response = await doFetch(buildUrl(cfg.baseUrl, path, options.query), { method, headers, body })
  } catch (cause) {
    const error = new ApiError({
      code: 'network_error',
      status: 0,
      message: cause instanceof Error ? cause.message : String(cause),
      requestId
    })
    cfg.onError?.(error)
    throw error
  }
  if (!response.ok) {
    const error = await parseError(response, requestId)
    cfg.onError?.(error)
    throw error
  }
  if (response.status === 204) {
    return undefined as T
  }
  if (options.responseType === 'blob') {
    return (await response.blob()) as T
  }
  const text = await response.text()
  if (options.responseType === 'text') {
    return text as T
  }
  return (text ? JSON.parse(text) : undefined) as T
}

/** PUT the image straight to Blob storage with the SAS URL (no auth header; the SAS is the auth). */
export async function putBlob(ticket: UploadTicket, blob: Blob): Promise<void> {
  const cfg = requireConfig()
  const doFetch = cfg.fetchImpl ?? fetch
  let response: Response
  try {
    response = await doFetch(ticket.upload_url, { method: ticket.method, headers: ticket.headers, body: blob })
  } catch (cause) {
    throw new ApiError({
      code: 'network_error',
      status: 0,
      message: cause instanceof Error ? cause.message : String(cause)
    })
  }
  if (!response.ok) {
    throw new ApiError({
      code: response.status === 403 ? 'sas_invalid' : 'upload_failed',
      status: response.status,
      requestId: response.headers.get('x-ms-request-id')
    })
  }
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) => request<T>('GET', path, options),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('POST', path, { ...options, body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>('PUT', path, { ...options, body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>('PATCH', path, { ...options, body }),
  del: <T = void>(path: string, options?: RequestOptions) => request<T>('DELETE', path, options)
}
