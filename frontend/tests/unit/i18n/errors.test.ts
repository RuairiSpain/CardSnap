import { describe, expect, it } from 'vitest'
import { ApiError } from '@/api/client'
import { i18n } from '@/i18n'
import { errorCode, errorMessage, errorParams, errorRequestId } from '@/i18n/errors'

const tr = { t: (k: string, p?: Record<string, unknown>) => i18n.global.t(k, p ?? {}), te: (k: string) => i18n.global.te(k) }

describe('error translation', () => {
  it('extracts codes from API errors and coded Errors', () => {
    expect(errorCode(new ApiError({ code: 'scan_not_found', status: 404 }))).toBe('scan_not_found')
    expect(errorCode(new Error('camera_denied'))).toBe('camera_denied')
    expect(errorCode(new Error('Something broke'))).toBe('unknown')
    expect(errorCode('nope')).toBe('unknown')
  })

  it('turns details into message params', () => {
    const error = new ApiError({ code: 'golfer_not_linked', status: 409, details: { positions: [1, 2], count: 3, nested: { a: 1 } } })
    expect(errorParams(error)).toEqual({ positions: '1, 2', count: 3 })
    expect(errorParams(new Error('x'))).toEqual({})
  })

  it('translates known codes and falls back to errors.unknown', () => {
    expect(errorMessage(new ApiError({ code: 'golfer_not_linked', status: 409, details: { positions: [2] } }), tr)).toBe(
      'Link a golfer for player(s) 2.'
    )
    expect(errorMessage(new ApiError({ code: 'totally_new', status: 500 }), tr)).toBe('Something went wrong. Please try again.')
  })

  it('exposes the request id', () => {
    expect(errorRequestId(new ApiError({ code: 'x', status: 500, requestId: 'req-1' }))).toBe('req-1')
    expect(errorRequestId(new Error('x'))).toBeNull()
  })
})
