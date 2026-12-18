import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  ApiError,
  PAYMENT_REQUIRED_CODES,
  api,
  buildUrl,
  configureClient,
  fallbackCode,
  isApiError,
  putBlob,
  request,
  resetClient
} from '@/api/client'

function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers }
  })
}

function setup(fetchImpl: ReturnType<typeof vi.fn>, clubId: string | null = 'club-1') {
  const onError = vi.fn()
  configureClient({
    baseUrl: 'http://api.test/',
    getAuthHeaders: async () => ({ Authorization: 'Bearer t' }),
    getClubId: () => clubId,
    onError,
    fetchImpl: fetchImpl as unknown as typeof fetch
  })
  return onError
}

afterEach(() => resetClient())

describe('ApiError', () => {
  it('carries code, status, details and request id', () => {
    const e = new ApiError({ code: 'trial_expired', status: 402 })
    expect(e.message).toBe('trial_expired')
    expect(e.details).toEqual({})
    expect(e.requestId).toBeNull()
    expect(e.isPaymentRequired).toBe(true)
    expect(new ApiError({ code: 'plan_limit_members', status: 400 }).isPaymentRequired).toBe(true)
    expect(new ApiError({ code: 'not_found', status: 404 }).isPaymentRequired).toBe(false)
    expect(isApiError(e)).toBe(true)
    expect(isApiError(new Error('x'))).toBe(false)
    expect(PAYMENT_REQUIRED_CODES).toContain('monthly_cap_reached')
  })

  it('maps statuses to fallback codes', () => {
    expect(fallbackCode(404)).toBe('not_found')
    expect(fallbackCode(413)).toBe('payload_too_large')
    expect(fallbackCode(418)).toBe('internal_error')
  })

  it('classifies transient errors and reads retry_after', () => {
    expect(new ApiError({ code: 'network_error', status: 0 }).isTransient).toBe(true)
    const limited = new ApiError({ code: 'rate_limited', status: 429, details: { retry_after: 12 } })
    expect(limited.retryAfter).toBe(12)
    expect(new ApiError({ code: 'internal_error', status: 500 }).isTransient).toBe(true)
    expect(new ApiError({ code: 'not_found', status: 404 }).isTransient).toBe(false)
    expect(new ApiError({ code: 'rate_limited', status: 429 }).retryAfter).toBeNull()
  })
})

describe('buildUrl', () => {
  it('joins the base URL, path and query, skipping empty values', () => {
    expect(buildUrl('http://a/', '/scans', { status: ['needs_review', 'failed'], q: '', x: null, y: undefined, limit: 5, b: false })).toBe(
      'http://a/api/v1/scans?status=needs_review&status=failed&limit=5&b=false'
    )
    expect(buildUrl('http://a', '/me')).toBe('http://a/api/v1/me')
  })
})

describe('request', () => {
  it('throws when the client is not configured', async () => {
    await expect(request('GET', '/me')).rejects.toThrow('not configured')
  })

  it('sends auth, tenant and request-id headers with a JSON body', async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => json({ ok: true }))
    setup(fetchImpl)
    await expect(api.post('/scans', { a: 1 })).resolves.toEqual({ ok: true })
    const [url, init] = fetchImpl.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/api/v1/scans')
    const headers = init.headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer t')
    expect(headers['X-Club-Id']).toBe('club-1')
    expect(headers['Content-Type']).toBe('application/json')
    expect(headers['X-Request-Id']).toMatch(/^[0-9a-f-]{36}$/)
    expect(init.body).toBe('{"a":1}')
  })

  it('supports public, user-scoped and explicit-club requests', async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => json({}))
    setup(fetchImpl, null)
    await api.get('/meta/plans', { auth: false, tenant: false })
    let headers = (fetchImpl.mock.calls[0] as [string, RequestInit])[1].headers as Record<string, string>
    expect(headers.Authorization).toBeUndefined()
    await api.get('/me', { tenant: false })
    headers = (fetchImpl.mock.calls[1] as [string, RequestInit])[1].headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer t')
    expect(headers['X-Club-Id']).toBeUndefined()
    await api.get('/club', { clubId: 'club-9' })
    headers = (fetchImpl.mock.calls[2] as [string, RequestInit])[1].headers as Record<string, string>
    expect(headers['X-Club-Id']).toBe('club-9')
  })

  it('fails early without a club for tenant endpoints', async () => {
    const fetchImpl = vi.fn()
    const onError = setup(fetchImpl, null)
    await expect(api.get('/dashboard')).rejects.toMatchObject({ code: 'club_header_required', status: 400 })
    expect(fetchImpl).not.toHaveBeenCalled()
    expect(onError).toHaveBeenCalled()
  })

  it('sends form data as-is', async () => {
    const fetchImpl = vi.fn<typeof fetch>(async () => json({ created: 1 }))
    setup(fetchImpl)
    const form = new FormData()
    await api.post('/golfers/import', undefined, { form })
    const init = (fetchImpl.mock.calls[0] as [string, RequestInit])[1]
    expect(init.body).toBe(form)
    expect((init.headers as Record<string, string>)['Content-Type']).toBeUndefined()
  })

  it('handles 204, blobs, text and empty bodies', async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(new Response('a,b', { status: 200 }))
      .mockResolvedValueOnce(new Response('plain', { status: 200 }))
      .mockResolvedValueOnce(new Response('', { status: 200 }))
    setup(fetchImpl)
    await expect(api.del('/x')).resolves.toBeUndefined()
    const blob = await api.get<Blob>('/x.csv', { responseType: 'blob' })
    expect(await blob.text()).toBe('a,b')
    await expect(api.get('/t', { responseType: 'text' })).resolves.toBe('plain')
    await expect(api.put('/e')).resolves.toBeUndefined()
  })

  it('parses error envelopes and calls onError', async () => {
    const fetchImpl = vi.fn(async () =>
      json({ error: { code: 'trial_limit_reached', message: 'x', details: { used_cards: 10 }, request_id: 'req-1' } }, 402)
    )
    const onError = setup(fetchImpl)
    const error = await api.patch('/scans/1', {}).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'trial_limit_reached', status: 402, requestId: 'req-1', details: { used_cards: 10 } })
    expect(onError).toHaveBeenCalledWith(error)
  })

  it('falls back to the status code and response header for non-envelope errors', async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(new Response('oops', { status: 503, headers: { 'x-request-id': 'hdr-1' } }))
      .mockResolvedValueOnce(json({ unexpected: true }, 404))
    setup(fetchImpl)
    await expect(api.get('/x')).rejects.toMatchObject({ code: 'service_unavailable', requestId: 'hdr-1' })
    const second = (await api.get('/y').catch((e: unknown) => e)) as ApiError
    expect(second.code).toBe('not_found')
    expect(second.requestId).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('copies Retry-After into details for 429 responses', async () => {
    const body = { error: { code: 'rate_limited', message: 'x', details: {}, request_id: 'r' } }
    setup(vi.fn().mockResolvedValueOnce(json(body, 429, { 'Retry-After': '30' })))
    const error = (await api.post('/scans', {}).catch((e: unknown) => e)) as ApiError
    expect(error.code).toBe('rate_limited')
    expect(error.retryAfter).toBe(30)
    expect(error.isTransient).toBe(true)
  })

  it('keeps retry_after from the envelope over the header', async () => {
    const details = { retry_after: 5 }
    const body = { error: { code: 'rate_limited', message: 'x', details, request_id: 'r' } }
    setup(vi.fn().mockResolvedValueOnce(json(body, 429, { 'Retry-After': '30' })))
    const error = (await api.get('/x').catch((e: unknown) => e)) as ApiError
    expect(error.retryAfter).toBe(5)
  })

  it('wraps network failures', async () => {
    const onError = setup(vi.fn().mockRejectedValueOnce(new TypeError('Failed to fetch')).mockRejectedValueOnce('down'))
    await expect(api.get('/x')).rejects.toMatchObject({ code: 'network_error', status: 0, message: 'Failed to fetch' })
    await expect(api.get('/x')).rejects.toMatchObject({ code: 'network_error', message: 'down' })
    expect(onError).toHaveBeenCalledTimes(2)
  })

  it('uses the global fetch by default', async () => {
    const spy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(json({ ok: 1 }))
    configureClient({ baseUrl: 'http://a', getAuthHeaders: async () => ({}), getClubId: () => 'c' })
    await expect(api.get('/x')).resolves.toEqual({ ok: 1 })
    expect(spy).toHaveBeenCalled()
  })
})

describe('putBlob', () => {
  const ticket = {
    upload_id: 'u1',
    upload_url: 'https://st.blob.core.windows.net/scans/x.jpg?sas',
    method: 'PUT' as const,
    headers: { 'x-ms-blob-type': 'BlockBlob', 'Content-Type': 'image/jpeg' },
    blob_path: 'scans/x.jpg',
    expires_at: '2026-05-01T09:45:00Z'
  }

  it('PUTs the bytes to the SAS URL without auth headers', async () => {
    const fetchImpl = vi.fn(async () => new Response(null, { status: 201 }))
    setup(fetchImpl)
    const blob = new Blob(['x'])
    await putBlob(ticket, blob)
    expect(fetchImpl).toHaveBeenCalledWith(ticket.upload_url, { method: 'PUT', headers: ticket.headers, body: blob })
  })

  it('maps SAS, upload and network failures', async () => {
    setup(
      vi
        .fn()
        .mockResolvedValueOnce(new Response(null, { status: 403, headers: { 'x-ms-request-id': 'ms-1' } }))
        .mockResolvedValueOnce(new Response(null, { status: 500 }))
        .mockRejectedValueOnce(new Error('offline'))
        .mockRejectedValueOnce('offline')
    )
    await expect(putBlob(ticket, new Blob())).rejects.toMatchObject({ code: 'sas_invalid', requestId: 'ms-1' })
    await expect(putBlob(ticket, new Blob())).rejects.toMatchObject({ code: 'upload_failed', status: 500 })
    await expect(putBlob(ticket, new Blob())).rejects.toMatchObject({ code: 'network_error', message: 'offline' })
    await expect(putBlob(ticket, new Blob())).rejects.toMatchObject({ code: 'network_error', message: 'offline' })
  })

  it('uses the global fetch by default', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 201 }))
    configureClient({ baseUrl: 'http://a', getAuthHeaders: async () => ({}), getClubId: () => null })
    await expect(putBlob(ticket, new Blob())).resolves.toBeUndefined()
  })
})
