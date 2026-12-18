import { describe, expect, it } from 'vitest'
import {
  BLUR_WARN_THRESHOLD,
  GLARE_WARN_RATIO,
  assessQuality,
  glareRatio,
  laplacianVariance,
  luminance,
  toGrayscale
} from '@/lib/quality'

function image(width: number, height: number, value: (x: number, y: number) => number): Uint8ClampedArray {
  const data = new Uint8ClampedArray(width * height * 4)
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const v = value(x, y)
      const o = (y * width + x) * 4
      data[o] = v
      data[o + 1] = v
      data[o + 2] = v
      data[o + 3] = 255
    }
  }
  return data
}

describe('quality', () => {
  it('uses the spec thresholds', () => {
    expect(BLUR_WARN_THRESHOLD).toBe(60)
    expect(GLARE_WARN_RATIO).toBe(0.02)
  })

  it('computes Rec. 601 luminance', () => {
    expect(luminance(255, 255, 255)).toBeCloseTo(255, 5)
    expect(luminance(0, 0, 0)).toBe(0)
    expect(luminance(255, 0, 0)).toBeCloseTo(76.245, 3)
  })

  it('converts RGBA to grayscale and rejects short buffers', () => {
    const gray = toGrayscale(image(2, 1, (x) => (x === 0 ? 0 : 200)), 2, 1)
    expect(Array.from(gray).map((v) => Math.round(v))).toEqual([0, 200])
    expect(() => toGrayscale(new Uint8ClampedArray(4), 2, 2)).toThrow(RangeError)
  })

  it('returns 0 Laplacian variance without an interior or for flat images', () => {
    expect(laplacianVariance([1, 2, 3, 4], 2, 2)).toBe(0)
    expect(laplacianVariance(new Array(16).fill(100), 4, 4)).toBe(0)
  })

  it('computes the variance of the 4-neighbour Laplacian', () => {
    const gray = new Array(25).fill(0)
    gray[12] = 100
    expect(laplacianVariance(gray, 5, 5)).toBeCloseTo(200000 / 9, 3)
  })

  it('measures the glare ratio', () => {
    expect(glareRatio(new Uint8ClampedArray(0), 0, 0)).toBe(0)
    expect(glareRatio(image(2, 1, (x) => (x === 0 ? 255 : 0)), 2, 1)).toBe(0.5)
  })

  it('flags flat images as blurry but not glare', () => {
    const result = assessQuality(image(10, 10, () => 128), 10, 10)
    expect(result.blurScore).toBe(0)
    expect(result.blurry).toBe(true)
    expect(result.glare).toBe(false)
  })

  it('accepts sharp images and flags bright ones', () => {
    const checker = assessQuality(image(10, 10, (x, y) => ((x + y) % 2 ? 255 : 0)), 10, 10)
    expect(checker.blurry).toBe(false)
    expect(checker.blurScore).toBeGreaterThan(BLUR_WARN_THRESHOLD)
    expect(checker.glare).toBe(true)
    expect(checker.glareRatio).toBe(0.5)
  })
})
