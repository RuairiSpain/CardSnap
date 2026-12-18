/** Template grid geometry (SPEC §3.3, §4.8, §6.1, API §8.1). All coordinates are normalized 0..1. */
import type {
  Box,
  GridOrientation,
  Point,
  TemplateDefinition,
  TemplateField,
  TemplateGrid,
  TemplateValidationError
} from '../api/types'

export const DIVIDER_SNAP = 0.002
export const MIN_DIVIDER_GAP = 0.004
export const MAX_PLAYERS = 4
export const MAX_HOLES = 18

export interface GridCell {
  line: string
  position: string
  lineIndex: number
  positionIndex: number
  box: Box
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

export function clamp01(value: number): number {
  return clamp(value, 0, 1)
}

export function round4(value: number): number {
  return Math.round(value * 10000) / 10000
}

export function snap(value: number, step = DIVIDER_SNAP): number {
  return round4(Math.round(value / step) * step)
}

/** Normalized box from two drag corners in any order, clamped to the image. */
export function rectFromPoints(a: { x: number; y: number }, b: { x: number; y: number }): Box {
  const x1 = clamp01(Math.min(a.x, b.x))
  const y1 = clamp01(Math.min(a.y, b.y))
  const x2 = clamp01(Math.max(a.x, b.x))
  const y2 = clamp01(Math.max(a.y, b.y))
  return { x: round4(x1), y: round4(y1), w: round4(x2 - x1), h: round4(y2 - y1) }
}

export function isBoxInBounds(box: Box): boolean {
  return box.x >= 0 && box.y >= 0 && box.w > 0 && box.h > 0 && box.x + box.w <= 1.0000001 && box.y + box.h <= 1.0000001
}

/** Smallest box edge a keyboard edit may produce (0.5% of the image). */
export const MIN_BOX_SIZE = 0.005
/** Keyboard nudge step (0.5%), and the coarse step with Shift (2.5%). */
export const NUDGE_STEP = 0.005
export const NUDGE_STEP_COARSE = 0.025

/** Keyboard alternative to dragging: move a box, keeping it inside the image. */
export function nudgeBox(box: Box, dx: number, dy: number): Box {
  return {
    ...box,
    x: round4(clamp(box.x + dx, 0, 1 - box.w)),
    y: round4(clamp(box.y + dy, 0, 1 - box.h))
  }
}

/** Keyboard alternative to drawing: resize from the bottom-right corner, keeping it inside the image. */
export function resizeBox(box: Box, dw: number, dh: number): Box {
  return {
    ...box,
    w: round4(clamp(box.w + dw, MIN_BOX_SIZE, 1 - box.x)),
    h: round4(clamp(box.h + dh, MIN_BOX_SIZE, 1 - box.y))
  }
}

/** Box from percentage inputs (0–100), clamped so it stays a valid in-bounds box. */
export function boxFromPercent(values: { x: number; y: number; w: number; h: number }): Box {
  const ratio = (n: number): number => (Number.isFinite(n) ? n / 100 : 0)
  const x = clamp(ratio(values.x), 0, 1 - MIN_BOX_SIZE)
  const y = clamp(ratio(values.y), 0, 1 - MIN_BOX_SIZE)
  return {
    x: round4(x),
    y: round4(y),
    w: round4(clamp(ratio(values.w), MIN_BOX_SIZE, 1 - x)),
    h: round4(clamp(ratio(values.h), MIN_BOX_SIZE, 1 - y))
  }
}

/** Default box for creating an element without a pointer (adjust it afterwards with the box editor). */
export function defaultNewBox(kind: 'grid' | 'field'): Box {
  return kind === 'grid' ? { x: 0.05, y: 0.25, w: 0.9, h: 0.5 } : { x: 0.35, y: 0.05, w: 0.3, h: 0.06 }
}

export function evenDividers(count: number): number[] {
  if (!Number.isInteger(count) || count < 1) {
    throw new RangeError('count must be a positive integer')
  }
  const out: number[] = []
  for (let i = 0; i <= count; i++) {
    out.push(round4(i / count))
  }
  return out
}

export function dividersValid(dividers: number[]): boolean {
  if (dividers.length < 2 || dividers[0] !== 0 || dividers[dividers.length - 1] !== 1) {
    return false
  }
  for (let i = 1; i < dividers.length; i++) {
    if ((dividers[i] as number) <= (dividers[i - 1] as number)) {
      return false
    }
  }
  return true
}

/** Move an inner divider, snapped to 0.002 and kept strictly between its neighbours. */
export function moveDivider(dividers: number[], index: number, value: number): number[] {
  if (index <= 0 || index >= dividers.length - 1) {
    return dividers.slice()
  }
  const lo = (dividers[index - 1] as number) + MIN_DIVIDER_GAP
  const hi = (dividers[index + 1] as number) - MIN_DIVIDER_GAP
  const next = dividers.slice()
  next[index] = round4(clamp(snap(value), lo, hi))
  return next
}

export function lineAxis(orientation: GridOrientation): 'rows' | 'cols' {
  return orientation === 'holes_across' ? 'rows' : 'cols'
}

export function lineDividers(grid: TemplateGrid): number[] {
  return grid.orientation === 'holes_across' ? grid.row_dividers : grid.col_dividers
}

export function positionDividers(grid: TemplateGrid): number[] {
  return grid.orientation === 'holes_across' ? grid.col_dividers : grid.row_dividers
}

export function splitGrid(grid: TemplateGrid): GridCell[] {
  const cells: GridCell[] = []
  const rows = grid.row_dividers
  const cols = grid.col_dividers
  for (let r = 0; r < rows.length - 1; r++) {
    for (let c = 0; c < cols.length - 1; c++) {
      const lineIndex = grid.orientation === 'holes_across' ? r : c
      const positionIndex = grid.orientation === 'holes_across' ? c : r
      const top = rows[r] as number
      const bottom = rows[r + 1] as number
      const left = cols[c] as number
      const right = cols[c + 1] as number
      cells.push({
        line: grid.lines[lineIndex] ?? 'ignore',
        position: grid.positions[positionIndex] ?? 'blank',
        lineIndex,
        positionIndex,
        box: {
          x: round4(grid.box.x + left * grid.box.w),
          y: round4(grid.box.y + top * grid.box.h),
          w: round4((right - left) * grid.box.w),
          h: round4((bottom - top) * grid.box.h)
        }
      })
    }
  }
  return cells
}

export function resizeRoles(roles: string[], count: number, filler: string): string[] {
  const out = roles.slice(0, count)
  while (out.length < count) {
    out.push(filler)
  }
  return out
}

export function defaultLineRoles(count: number): string[] {
  const seed = ['hole', 'par', 'si', 'score:1', 'score:2', 'score:3', 'score:4']
  return resizeRoles(seed, count, 'ignore')
}

export function defaultPositionRoles(count: number): string[] {
  const roles: string[] = ['label']
  for (let h = 1; h <= MAX_HOLES && roles.length < count; h++) {
    roles.push(`h${h}`)
  }
  return resizeRoles(roles, count, 'blank')
}

export function makeGrid(
  id: string,
  box: Box,
  lineCount: number,
  positionCount: number,
  orientation: GridOrientation = 'holes_across'
): TemplateGrid {
  const across = orientation === 'holes_across'
  return {
    id,
    orientation,
    box,
    row_dividers: evenDividers(across ? lineCount : positionCount),
    col_dividers: evenDividers(across ? positionCount : lineCount),
    lines: defaultLineRoles(lineCount),
    positions: defaultPositionRoles(positionCount)
  }
}

/** Change the number of lines/positions, re-spacing only the changed axis. */
export function setGridShape(grid: TemplateGrid, lineCount: number, positionCount: number): TemplateGrid {
  const across = grid.orientation === 'holes_across'
  const currentLines = lineDividers(grid).length - 1
  const currentPositions = positionDividers(grid).length - 1
  const newLineDividers = lineCount === currentLines ? lineDividers(grid) : evenDividers(lineCount)
  const newPositionDividers =
    positionCount === currentPositions ? positionDividers(grid) : evenDividers(positionCount)
  return {
    ...grid,
    row_dividers: across ? newLineDividers : newPositionDividers,
    col_dividers: across ? newPositionDividers : newLineDividers,
    lines: resizeRoles(grid.lines, lineCount, 'ignore'),
    positions: resizeRoles(grid.positions, positionCount, 'blank')
  }
}

/** Swap orientation: lines stay lines, so the divider arrays swap axes. */
export function toggleOrientation(grid: TemplateGrid): TemplateGrid {
  return {
    ...grid,
    orientation: grid.orientation === 'holes_across' ? 'holes_down' : 'holes_across',
    row_dividers: grid.col_dividers,
    col_dividers: grid.row_dividers
  }
}

const PLAYER_LINE_PREFIXES = ['player_name', 'hcp', 'score', 'points']

export function lineRoleOptions(teeIds: string[]): string[] {
  const options = ['hole', 'par', 'si', 'yards:unassigned', ...teeIds.map((id) => `yards:${id}`)]
  for (const prefix of PLAYER_LINE_PREFIXES) {
    for (let n = 1; n <= MAX_PLAYERS; n++) {
      options.push(`${prefix}:${n}`)
    }
  }
  options.push('ignore')
  return options
}

export function positionRoleOptions(): string[] {
  const options: string[] = []
  for (let h = 1; h <= MAX_HOLES; h++) {
    options.push(`h${h}`)
  }
  return [...options, 'out', 'in', 'total', 'label', 'hcp', 'net', 'blank']
}

export function fieldKeyOptions(): string[] {
  const keys = ['date', 'competition_name', 'marker_name', 'marker_signature']
  for (const prefix of ['player_signature', 'player_name', 'hcp']) {
    for (let n = 1; n <= MAX_PLAYERS; n++) {
      keys.push(`${prefix}:${n}`)
    }
  }
  return keys
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

type RoleCheck = 'ok' | 'role_unknown' | 'player_out_of_range'

function checkPlayerRole(role: string, prefixes: string[]): RoleCheck | null {
  const match = /^([a-z_]+):(\d+)$/.exec(role)
  if (!match || !prefixes.includes(match[1] as string)) {
    return null
  }
  const n = Number(match[2])
  return n >= 1 && n <= MAX_PLAYERS ? 'ok' : 'player_out_of_range'
}

export function checkLineRole(role: string): RoleCheck {
  if (['hole', 'par', 'si', 'ignore', 'yards:unassigned'].includes(role)) {
    return 'ok'
  }
  if (role.startsWith('yards:')) {
    return UUID_RE.test(role.slice(6)) ? 'ok' : 'role_unknown'
  }
  return checkPlayerRole(role, PLAYER_LINE_PREFIXES) ?? 'role_unknown'
}

export function checkPositionRole(role: string): RoleCheck {
  return positionRoleOptions().includes(role) ? 'ok' : 'role_unknown'
}

export function checkFieldKey(key: string): RoleCheck {
  if (['date', 'competition_name', 'marker_name', 'marker_signature'].includes(key)) {
    return 'ok'
  }
  if (/^custom:[a-z0-9]+(?:-[a-z0-9]+)*$/.test(key)) {
    return 'ok'
  }
  return checkPlayerRole(key, ['player_signature', 'player_name', 'hcp']) ?? 'role_unknown'
}

export function intersectionArea(a: Box, b: Box): number {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)
  const h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y)
  return w > 0 && h > 0 ? w * h : 0
}

export function iou(a: Box, b: Box): number {
  const inter = intersectionArea(a, b)
  const union = a.w * a.h + b.w * b.h - inter
  return union > 0 ? inter / union : 0
}

function holeNumber(position: string): number | null {
  const match = /^h(\d+)$/.exec(position)
  return match ? Number(match[1]) : null
}

/** Client-side preview of the server validation (SPEC §4.8). The server remains authoritative. */
export function validateDefinition(defn: TemplateDefinition): TemplateValidationError[] {
  const errors: TemplateValidationError[] = []
  const holesByPlayer = new Map<string, Set<number>>()
  defn.grids.forEach((grid, g) => {
    const base = `grids[${g}]`
    if (!isBoxInBounds(grid.box)) {
      errors.push({ code: 'box_out_of_bounds', path: `${base}.box` })
    }
    if (!dividersValid(grid.row_dividers)) {
      errors.push({ code: 'dividers_invalid', path: `${base}.row_dividers` })
    }
    if (!dividersValid(grid.col_dividers)) {
      errors.push({ code: 'dividers_invalid', path: `${base}.col_dividers` })
    }
    if (
      grid.lines.length !== lineDividers(grid).length - 1 ||
      grid.positions.length !== positionDividers(grid).length - 1
    ) {
      errors.push({ code: 'roles_count_mismatch', path: base })
    }
    grid.lines.forEach((role, i) => {
      const check = checkLineRole(role)
      if (check !== 'ok') {
        errors.push({ code: check, path: `${base}.lines[${i}]` })
      }
    })
    const holePositions: { hole: number; index: number }[] = []
    grid.positions.forEach((role, i) => {
      const check = checkPositionRole(role)
      if (check !== 'ok') {
        errors.push({ code: check, path: `${base}.positions[${i}]` })
      }
      const hole = holeNumber(role)
      if (hole !== null) {
        holePositions.push({ hole, index: i })
      }
    })
    grid.lines.forEach((role, i) => {
      if (!/^score:[1-4]$/.test(role)) {
        return
      }
      if (holePositions.length < 9) {
        errors.push({ code: 'too_few_holes', path: `${base}.lines[${i}]` })
      }
      const seen = holesByPlayer.get(role) ?? new Set<number>()
      for (const { hole, index } of holePositions) {
        if (seen.has(hole)) {
          errors.push({ code: 'duplicate_hole', path: `${base}.positions[${index}]` })
        }
        seen.add(hole)
      }
      holesByPlayer.set(role, seen)
    })
  })
  defn.fields.forEach((field, f) => {
    if (!isBoxInBounds(field.box)) {
      errors.push({ code: 'box_out_of_bounds', path: `fields[${f}].box` })
    }
    const check = checkFieldKey(field.key)
    if (check !== 'ok') {
      errors.push({ code: check, path: `fields[${f}].key` })
    }
    for (let o = 0; o < f; o++) {
      const other = defn.fields[o] as TemplateField
      if (iou(field.box, other.box) > 0.5) {
        errors.push({ code: 'fields_overlap', path: `fields[${f}].box` })
      }
    }
  })
  return errors
}

export function nextId(prefix: string, existing: string[]): string {
  let n = 1
  while (existing.includes(`${prefix}${n}`)) {
    n++
  }
  return `${prefix}${n}`
}

export function emptyDefinition(): TemplateDefinition {
  return { schema_version: 1, fields: [], grids: [] }
}

export function polygonBounds(points: Point[]): Box {
  const xs = points.map((p) => p[0])
  const ys = points.map((p) => p[1])
  const x = Math.min(...xs)
  const y = Math.min(...ys)
  return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y }
}

/** Bounding box plus `pad` (fraction of the box size) on every side, clamped to the image. */
export function paddedBox(box: Box, pad = 0.3): Box {
  const x1 = clamp01(box.x - box.w * pad)
  const y1 = clamp01(box.y - box.h * pad)
  const x2 = clamp01(box.x + box.w * (1 + pad))
  const y2 = clamp01(box.y + box.h * (1 + pad))
  return { x: x1, y: y1, w: x2 - x1, h: y2 - y1 }
}

export function boxToPolygon(box: Box): Point[] {
  return [
    [box.x, box.y],
    [box.x + box.w, box.y],
    [box.x + box.w, box.y + box.h],
    [box.x, box.y + box.h]
  ]
}

export function toPixels(points: Point[], width: number, height: number): number[] {
  return points.flatMap((p) => [p[0] * width, p[1] * height])
}

/** Split "score:2" into { base: "score", arg: "2" }; plain roles have arg null. */
export function parseRole(role: string): { base: string; arg: string | null } {
  const index = role.indexOf(':')
  return index < 0 ? { base: role, arg: null } : { base: role.slice(0, index), arg: role.slice(index + 1) }
}

export interface CropView {
  width: number
  height: number
  backgroundWidth: number
  backgroundHeight: number
  offsetX: number
  offsetY: number
}

/**
 * CSS background geometry showing a polygon's bounding box + 30% padding at `zoom`× the image pixel size,
 * shrunk to fit `maxWidth` (FR-5.2 zoomed crop).
 */
export function cropView(points: Point[], imageWidth: number, imageHeight: number, zoom = 3, maxWidth = 480): CropView {
  const crop = paddedBox(polygonBounds(points), 0.3)
  const cropPxW = Math.max(1, crop.w * imageWidth)
  const cropPxH = Math.max(1, crop.h * imageHeight)
  const scale = Math.min(zoom, maxWidth / cropPxW)
  return {
    width: Math.round(cropPxW * scale),
    height: Math.round(cropPxH * scale),
    backgroundWidth: Math.round(imageWidth * scale),
    backgroundHeight: Math.round(imageHeight * scale),
    offsetX: Math.round(crop.x * imageWidth * scale),
    offsetY: Math.round(crop.y * imageHeight * scale)
  }
}

/** Zoom factor that keeps a point under the cursor fixed (wheel zoom). */
export function zoomAt(
  scale: number,
  position: { x: number; y: number },
  pointer: { x: number; y: number },
  deltaY: number,
  factor = 1.1,
  min = 0.2,
  max = 8
): { scale: number; position: { x: number; y: number } } {
  const next = clamp(deltaY > 0 ? scale / factor : scale * factor, min, max)
  const anchor = { x: (pointer.x - position.x) / scale, y: (pointer.y - position.y) / scale }
  return {
    scale: next,
    position: { x: pointer.x - anchor.x * next, y: pointer.y - anchor.y * next }
  }
}
