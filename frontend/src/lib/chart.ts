/** Geometry for the lightweight SVG handicap chart (HI history line + differential points, FR-6.3). */

export interface DatedValue {
  date: string
  value: number
}

export interface ChartPoint extends DatedValue {
  x: number
  y: number
}

export interface ChartModel {
  empty: boolean
  hiPath: string
  hiPoints: ChartPoint[]
  diffPoints: ChartPoint[]
  yTicks: { y: number; value: number }[]
  xTicks: { x: number; date: string }[]
}

export interface ChartBox {
  width: number
  height: number
  padding: { top: number; right: number; bottom: number; left: number }
}

function toTime(date: string): number {
  return Date.parse(`${date.slice(0, 10)}T00:00:00Z`)
}

function niceStep(range: number, ticks: number): number {
  const raw = range / Math.max(1, ticks)
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  const normalized = raw / magnitude
  const nice = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10
  return nice * magnitude
}

export function buildHandicapChart(history: DatedValue[], differentials: DatedValue[], box: ChartBox): ChartModel {
  const all = [...history, ...differentials]
  if (all.length === 0) {
    return { empty: true, hiPath: '', hiPoints: [], diffPoints: [], yTicks: [], xTicks: [] }
  }
  const times = all.map((p) => toTime(p.date))
  let tMin = Math.min(...times)
  let tMax = Math.max(...times)
  if (tMin === tMax) {
    tMin -= 86_400_000
    tMax += 86_400_000
  }
  const values = all.map((p) => p.value)
  let vMin = Math.floor(Math.min(...values))
  let vMax = Math.ceil(Math.max(...values))
  if (vMin === vMax) {
    vMin -= 1
    vMax += 1
  }
  const step = niceStep(vMax - vMin, 4)
  vMin = Math.floor(vMin / step) * step
  vMax = Math.ceil(vMax / step) * step
  const { width, height, padding } = box
  const plotW = width - padding.left - padding.right
  const plotH = height - padding.top - padding.bottom
  const sx = (date: string): number => padding.left + ((toTime(date) - tMin) / (tMax - tMin)) * plotW
  const sy = (value: number): number => padding.top + (1 - (value - vMin) / (vMax - vMin)) * plotH
  const project = (p: DatedValue): ChartPoint => ({ ...p, x: round1(sx(p.date)), y: round1(sy(p.value)) })
  const hiPoints = history
    .slice()
    .sort((a, b) => toTime(a.date) - toTime(b.date))
    .map(project)
  const diffPoints = differentials.map(project)
  const hiPath = hiPoints.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x},${p.y}`).join(' ')
  const yTicks: { y: number; value: number }[] = []
  for (let v = vMin; v <= vMax + 1e-9; v += step) {
    const value = Math.round(v * 10) / 10
    yTicks.push({ y: round1(sy(value)), value })
  }
  const sortedDates = all.map((p) => p.date.slice(0, 10)).sort()
  const first = sortedDates[0] as string
  const lastDate = sortedDates[sortedDates.length - 1] as string
  const xTicks = first === lastDate ? [{ x: round1(sx(first)), date: first }] : [first, lastDate].map((d) => ({ x: round1(sx(d)), date: d }))
  return { empty: false, hiPath, hiPoints, diffPoints, yTicks, xTicks }
}

function round1(value: number): number {
  return Math.round(value * 10) / 10
}
