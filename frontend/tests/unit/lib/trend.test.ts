import { describe, expect, it } from 'vitest'
import { buildTrend, DEFAULT_BOX, labelIndexes, niceMax } from '@/lib/trend'

describe('trend chart geometry', () => {
  it('rounds the axis maximum to 1/2/5 × 10^n', () => {
    expect(niceMax(0)).toBe(1)
    expect(niceMax(1)).toBe(1)
    expect(niceMax(7)).toBe(10)
    expect(niceMax(10)).toBe(10)
    expect(niceMax(13)).toBe(20)
    expect(niceMax(42)).toBe(50)
  })

  it('spreads x labels and always keeps the ends', () => {
    expect(labelIndexes(0, 6)).toEqual([])
    expect(labelIndexes(3, 6)).toEqual([0, 1, 2])
    const many = labelIndexes(31, 6)
    expect(many[0]).toBe(0)
    expect(many[many.length - 1]).toBe(30)
    expect(many.length).toBeLessThanOrEqual(6)
  })

  it('handles an empty series', () => {
    const model = buildTrend([])
    expect(model.empty).toBe(true)
    expect(model.bars).toEqual([])
    expect(model.line).toBe('')
  })

  it('builds bars, a line and an area inside the plot box', () => {
    const box = { width: 100, height: 60, padding: { top: 10, right: 0, bottom: 10, left: 0 } }
    const model = buildTrend(
      [
        { period: '2026-05-01', value: 0 },
        { period: '2026-05-02', value: 10 }
      ],
      box
    )
    expect(model.empty).toBe(false)
    expect(model.max).toBe(10)
    expect(model.line).toBe('M25,50 L75,10')
    expect(model.area).toBe('M25,50 L75,10 L75,50 L25,50 Z')
    expect(model.bars[1]).toEqual({ x: 57.5, y: 10, width: 35, height: 40, period: '2026-05-02', value: 10 })
    expect(model.bars[0]?.height).toBe(0)
    expect(model.yTicks.map((t) => t.value)).toEqual([0, 5, 10])
    expect(model.xLabels.map((l) => l.period)).toEqual(['2026-05-01', '2026-05-02'])
    expect(DEFAULT_BOX.width).toBeGreaterThan(0)
    expect(buildTrend([{ period: 'x', value: 3 }]).bars).toHaveLength(1)
  })
})
