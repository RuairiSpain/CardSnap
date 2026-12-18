import { describe, expect, it } from 'vitest'
import { JPEG_QUALITY, MAX_UPLOAD_SIDE, fitWithin } from '@/lib/image'

describe('fitWithin', () => {
  it('uses the spec constants', () => {
    expect(MAX_UPLOAD_SIDE).toBe(2000)
    expect(JPEG_QUALITY).toBe(0.85)
  })

  it('never upscales', () => {
    expect(fitWithin(1600, 1000, 2000)).toEqual({ width: 1600, height: 1000 })
  })

  it('scales the longest side down to the limit (landscape and portrait)', () => {
    expect(fitWithin(4000, 2500, 2000)).toEqual({ width: 2000, height: 1250 })
    expect(fitWithin(3000, 4000, 2000)).toEqual({ width: 1500, height: 2000 })
  })

  it('keeps at least one pixel', () => {
    expect(fitWithin(10000, 1, 100)).toEqual({ width: 100, height: 1 })
  })

  it('rejects empty sizes', () => {
    expect(() => fitWithin(0, 10, 100)).toThrow(RangeError)
    expect(() => fitWithin(10, -1, 100)).toThrow(RangeError)
  })
})
