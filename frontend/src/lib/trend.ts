/** Geometry for the lightweight SVG trend chart of the platform dashboard (no chart library, ADR-0027). */

export interface TrendPoint {
  period: string
  value: number
}

export interface TrendBox {
  width: number
  height: number
  padding: { top: number; right: number; bottom: number; left: number }
}

export interface TrendBar {
  x: number
  y: number
  width: number
  height: number
  period: string
  value: number
}

export interface TrendModel {
  empty: boolean
  max: number
  line: string
  area: string
  bars: TrendBar[]
  yTicks: { y: number; value: number }[]
  xLabels: { x: number; period: string }[]
}

export const DEFAULT_BOX: TrendBox = { width: 640, height: 200, padding: { top: 12, right: 12, bottom: 28, left: 40 } }

/** 1, 2 or 5 × 10^n at or above `value` (≥ 1). */
export function niceMax(value: number): number {
  if (value <= 1) {
    return 1
  }
  const magnitude = 10 ** Math.floor(Math.log10(value))
  const normalized = value / magnitude
  const nice = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10
  return nice * magnitude
}

function round1(value: number): number {
  return Math.round(value * 10) / 10
}

/** Labels for at most `maxLabels` evenly spread points (first and last always included). */
export function labelIndexes(count: number, maxLabels: number): number[] {
  if (count <= 0) {
    return []
  }
  if (count <= maxLabels) {
    return Array.from({ length: count }, (_, i) => i)
  }
  const step = (count - 1) / (maxLabels - 1)
  return Array.from(new Set(Array.from({ length: maxLabels }, (_, i) => Math.round(i * step))))
}

export function buildTrend(points: TrendPoint[], box: TrendBox = DEFAULT_BOX, maxLabels = 6): TrendModel {
  const { width, height, padding } = box
  const plotW = width - padding.left - padding.right
  const plotH = height - padding.top - padding.bottom
  const max = niceMax(Math.max(0, ...points.map((p) => p.value)))
  if (points.length === 0) {
    return { empty: true, max, line: '', area: '', bars: [], yTicks: [], xLabels: [] }
  }
  const slot = plotW / points.length
  const sx = (i: number): number => round1(padding.left + slot * (i + 0.5))
  const sy = (v: number): number => round1(padding.top + (1 - v / max) * plotH)
  const baseline = round1(padding.top + plotH)
  const coords = points.map((p, i) => ({ x: sx(i), y: sy(p.value) }))
  const line = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x},${c.y}`).join(' ')
  const first = coords[0] as { x: number; y: number }
  const last = coords[coords.length - 1] as { x: number; y: number }
  const area = `${line} L${last.x},${baseline} L${first.x},${baseline} Z`
  const barW = round1(Math.max(1, slot * 0.7))
  const bars = points.map((p, i) => {
    const y = sy(p.value)
    return { x: round1(sx(i) - barW / 2), y, width: barW, height: round1(baseline - y), period: p.period, value: p.value }
  })
  const yTicks = [0, 0.5, 1].map((f) => ({ y: sy(max * f), value: round1(max * f) }))
  const xLabels = labelIndexes(points.length, maxLabels).map((i) => ({ x: sx(i), period: (points[i] as TrendPoint).period }))
  return { empty: false, max, line, area, bars, yTicks, xLabels }
}
