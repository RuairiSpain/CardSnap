import { describe, expect, it } from 'vitest'
import { buildHandicapChart } from '@/lib/chart'

const BOX = { width: 640, height: 240, padding: { top: 16, right: 16, bottom: 28, left: 44 } }

function ticks(values: number[]): number[] {
  return buildHandicapChart(
    values.map((value, i) => ({ date: `2026-0${i + 1}-01`, value })),
    [],
    BOX
  ).yTicks.map((t) => t.value)
}

describe('buildHandicapChart', () => {
  it('is empty without data', () => {
    expect(buildHandicapChart([], [], BOX)).toEqual({
      empty: true,
      hiPath: '',
      hiPoints: [],
      diffPoints: [],
      yTicks: [],
      xTicks: []
    })
  })

  it('handles a single point by widening the ranges', () => {
    const model = buildHandicapChart([{ date: '2026-05-01', value: 12 }], [], BOX)
    expect(model.empty).toBe(false)
    expect(model.hiPath).toMatch(/^M/)
    expect(model.xTicks).toHaveLength(1)
    expect(model.yTicks[0]?.value).toBe(11)
    const point = model.hiPoints[0]
    expect(point?.x).toBe(334)
    expect(point?.y).toBe(114)
  })

  it('sorts the HI line by date and keeps points inside the plot', () => {
    const model = buildHandicapChart(
      [
        { date: '2026-05-01', value: 11.9 },
        { date: '2026-01-01', value: 12.4 }
      ],
      [{ date: '2026-03-01T00:00:00Z', value: 6.4 }],
      BOX
    )
    expect(model.hiPoints.map((p) => p.date)).toEqual(['2026-01-01', '2026-05-01'])
    expect(model.hiPath.startsWith('M44,')).toBe(true)
    expect(model.hiPath).toContain(' L624,')
    expect(model.diffPoints).toHaveLength(1)
    for (const p of [...model.hiPoints, ...model.diffPoints]) {
      expect(p.x).toBeGreaterThanOrEqual(44)
      expect(p.x).toBeLessThanOrEqual(624)
      expect(p.y).toBeGreaterThanOrEqual(16)
      expect(p.y).toBeLessThanOrEqual(212)
    }
    expect(model.xTicks.map((t) => t.date)).toEqual(['2026-01-01', '2026-05-01'])
  })

  it('chooses nice tick steps of 1, 2, 5 and 10', () => {
    expect(ticks([10, 14])).toEqual([10, 11, 12, 13, 14])
    expect(ticks([0, 8])).toEqual([0, 2, 4, 6, 8])
    expect(ticks([0, 17])).toEqual([0, 5, 10, 15, 20])
    expect(ticks([0, 35])).toEqual([0, 10, 20, 30, 40])
  })
})
