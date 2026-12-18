import { describe, expect, it } from 'vitest'
import type { TemplateDefinition, TemplateGrid } from '@/api/types'
import {
  boxFromPercent,
  defaultNewBox,
  MIN_BOX_SIZE,
  nudgeBox,
  resizeBox,
  boxToPolygon,
  checkFieldKey,
  checkLineRole,
  checkPositionRole,
  clamp,
  clamp01,
  cropView,
  defaultLineRoles,
  defaultPositionRoles,
  dividersValid,
  emptyDefinition,
  evenDividers,
  fieldKeyOptions,
  intersectionArea,
  iou,
  isBoxInBounds,
  lineAxis,
  lineRoleOptions,
  makeGrid,
  moveDivider,
  nextId,
  paddedBox,
  parseRole,
  polygonBounds,
  positionRoleOptions,
  rectFromPoints,
  resizeRoles,
  round4,
  setGridShape,
  snap,
  splitGrid,
  toPixels,
  toggleOrientation,
  validateDefinition,
  zoomAt
} from '@/lib/geometry'
import { UUID } from '../../fixtures'

function grid(overrides: Partial<TemplateGrid> = {}): TemplateGrid {
  return {
    id: 'g1',
    orientation: 'holes_across',
    box: { x: 0.1, y: 0.2, w: 0.4, h: 0.2 },
    row_dividers: [0, 0.5, 1],
    col_dividers: [0, 0.5, 1],
    lines: ['hole', 'score:1'],
    positions: ['label', 'h1'],
    ...overrides
  }
}

function nineHoleGrid(id: string, firstHole: number): TemplateGrid {
  const positions = ['label', ...Array.from({ length: 9 }, (_, i) => `h${firstHole + i}`)]
  return {
    id,
    orientation: 'holes_across',
    box: { x: 0.05, y: 0.1, w: 0.9, h: 0.3 },
    row_dividers: evenDividers(2),
    col_dividers: evenDividers(10),
    lines: ['hole', 'score:1'],
    positions
  }
}

describe('basic maths', () => {
  it('clamps and rounds', () => {
    expect(clamp(5, 0, 3)).toBe(3)
    expect(clamp(-1, 0, 3)).toBe(0)
    expect(clamp01(1.5)).toBe(1)
    expect(round4(0.123456)).toBe(0.1235)
  })

  it('snaps to 0.002 by default', () => {
    expect(snap(0.1234)).toBe(0.124)
    expect(snap(0.55, 0.1)).toBe(0.6)
  })

  it('builds normalized rectangles from drag points in any order, clamped', () => {
    expect(rectFromPoints({ x: 0.5, y: 0.6 }, { x: 0.1, y: 0.2 })).toEqual({ x: 0.1, y: 0.2, w: 0.4, h: 0.4 })
    expect(rectFromPoints({ x: -0.1, y: 0.5 }, { x: 1.2, y: 0.7 })).toEqual({ x: 0, y: 0.5, w: 1, h: 0.2 })
  })

  it('checks boxes lie within the image', () => {
    expect(isBoxInBounds({ x: 0, y: 0, w: 1, h: 1 })).toBe(true)
    expect(isBoxInBounds({ x: -0.1, y: 0, w: 0.5, h: 0.5 })).toBe(false)
    expect(isBoxInBounds({ x: 0.1, y: 0.1, w: 0, h: 0.5 })).toBe(false)
    expect(isBoxInBounds({ x: 0.6, y: 0.1, w: 0.5, h: 0.5 })).toBe(false)
  })
})

describe('keyboard box editing', () => {
  it('nudges and resizes inside the image', () => {
    const box = { x: 0.1, y: 0.1, w: 0.2, h: 0.2 }
    expect(nudgeBox({ ...box, x: 0.9 }, 0.05, -0.2)).toEqual({ x: 0.8, y: 0, w: 0.2, h: 0.2 })
    expect(nudgeBox(box, 0.005, 0.025)).toEqual({ x: 0.105, y: 0.125, w: 0.2, h: 0.2 })
    const resized = resizeBox({ x: 0.5, y: 0.5, w: 0.2, h: 0.2 }, 0.5, -0.5)
    expect(resized).toEqual({ x: 0.5, y: 0.5, w: 0.5, h: MIN_BOX_SIZE })
  })

  it('builds boxes from percentage inputs', () => {
    expect(boxFromPercent({ x: 10, y: 20, w: 30, h: 40 })).toEqual({ x: 0.1, y: 0.2, w: 0.3, h: 0.4 })
    const clamped = boxFromPercent({ x: 99.9, y: 120, w: -5, h: Number.NaN })
    expect(clamped).toEqual({ x: 0.995, y: 0.995, w: 0.005, h: 0.005 })
    expect(boxFromPercent({ x: 50, y: 50, w: 80, h: 10 })).toEqual({ x: 0.5, y: 0.5, w: 0.5, h: 0.1 })
  })

  it('offers default boxes for pointer-free creation', () => {
    expect(isBoxInBounds(defaultNewBox('grid'))).toBe(true)
    expect(isBoxInBounds(defaultNewBox('field'))).toBe(true)
  })
})

describe('dividers', () => {
  it('creates even dividers', () => {
    expect(evenDividers(4)).toEqual([0, 0.25, 0.5, 0.75, 1])
    expect(evenDividers(3)).toEqual([0, 0.3333, 0.6667, 1])
    expect(() => evenDividers(0)).toThrow(RangeError)
    expect(() => evenDividers(1.5)).toThrow(RangeError)
  })

  it('validates divider arrays', () => {
    expect(dividersValid([0, 0.5, 1])).toBe(true)
    expect(dividersValid([0])).toBe(false)
    expect(dividersValid([0.1, 1])).toBe(false)
    expect(dividersValid([0, 0.9])).toBe(false)
    expect(dividersValid([0, 0.6, 0.5, 1])).toBe(false)
  })

  it('moves inner dividers with snapping and neighbour limits', () => {
    expect(moveDivider([0, 0.5, 1], 1, 0.3001)).toEqual([0, 0.3, 1])
    expect(moveDivider([0, 0.5, 1], 1, 0)).toEqual([0, 0.004, 1])
    expect(moveDivider([0, 0.5, 1], 1, 1)).toEqual([0, 0.996, 1])
  })

  it('never moves the outer dividers', () => {
    const dividers = [0, 0.5, 1]
    const moved = moveDivider(dividers, 0, 0.2)
    expect(moved).toEqual(dividers)
    expect(moved === dividers).toBe(false)
    expect(moveDivider(dividers, 2, 0.2)).toEqual(dividers)
  })
})

describe('grids', () => {
  it('maps lines to rows when holes run across', () => {
    expect(lineAxis('holes_across')).toBe('rows')
    expect(lineAxis('holes_down')).toBe('cols')
    const cells = splitGrid(grid())
    expect(cells).toHaveLength(4)
    expect(cells[1]).toEqual({
      line: 'hole',
      position: 'h1',
      lineIndex: 0,
      positionIndex: 1,
      box: { x: 0.3, y: 0.2, w: 0.2, h: 0.1 }
    })
  })

  it('maps lines to columns when holes run down', () => {
    const cells = splitGrid(grid({ orientation: 'holes_down' }))
    expect(cells[1]?.line).toBe('score:1')
    expect(cells[1]?.position).toBe('label')
  })

  it('falls back to ignore/blank for missing roles', () => {
    const cells = splitGrid(grid({ lines: [], positions: [] }))
    expect(cells[0]?.line).toBe('ignore')
    expect(cells[0]?.position).toBe('blank')
  })

  it('resizes role lists', () => {
    expect(resizeRoles(['a', 'b', 'c'], 2, 'x')).toEqual(['a', 'b'])
    expect(resizeRoles(['a'], 3, 'x')).toEqual(['a', 'x', 'x'])
  })

  it('suggests default roles', () => {
    expect(defaultLineRoles(2)).toEqual(['hole', 'par'])
    expect(defaultLineRoles(8)).toEqual(['hole', 'par', 'si', 'score:1', 'score:2', 'score:3', 'score:4', 'ignore'])
    expect(defaultPositionRoles(3)).toEqual(['label', 'h1', 'h2'])
    const many = defaultPositionRoles(21)
    expect(many).toHaveLength(21)
    expect(many[18]).toBe('h18')
    expect(many[20]).toBe('blank')
  })

  it('makes grids in both orientations', () => {
    const across = makeGrid('g1', { x: 0, y: 0, w: 1, h: 1 }, 2, 4)
    expect(across.row_dividers).toHaveLength(3)
    expect(across.col_dividers).toHaveLength(5)
    const down = makeGrid('g2', { x: 0, y: 0, w: 1, h: 1 }, 2, 4, 'holes_down')
    expect(down.row_dividers).toHaveLength(5)
    expect(down.col_dividers).toHaveLength(3)
    expect(down.lines).toEqual(['hole', 'par'])
  })

  it('reshapes only the changed axis', () => {
    const g = grid({ row_dividers: [0, 0.3, 1] })
    const sameLines = setGridShape(g, 2, 3)
    expect(sameLines.row_dividers).toEqual([0, 0.3, 1])
    expect(sameLines.col_dividers).toEqual([0, 0.3333, 0.6667, 1])
    expect(sameLines.positions).toEqual(['label', 'h1', 'blank'])
    const down = setGridShape(grid({ orientation: 'holes_down', col_dividers: [0, 0.3, 1] }), 3, 2)
    expect(down.col_dividers).toEqual([0, 0.3333, 0.6667, 1])
    expect(down.row_dividers).toEqual([0, 0.5, 1])
    expect(down.lines).toEqual(['hole', 'score:1', 'ignore'])
  })

  it('toggles orientation by swapping divider axes', () => {
    const g = grid({ row_dividers: [0, 0.3, 1] })
    const flipped = toggleOrientation(g)
    expect(flipped.orientation).toBe('holes_down')
    expect(flipped.col_dividers).toEqual([0, 0.3, 1])
    expect(toggleOrientation(flipped).orientation).toBe('holes_across')
  })
})

describe('roles', () => {
  it('lists role options', () => {
    const lines = lineRoleOptions(['t1'])
    expect(lines).toContain('yards:t1')
    expect(lines).toContain('points:4')
    expect(lines[lines.length - 1]).toBe('ignore')
    expect(lines).toHaveLength(22)
    expect(positionRoleOptions()).toHaveLength(25)
    expect(fieldKeyOptions()).toHaveLength(16)
  })

  it('checks line roles', () => {
    expect(checkLineRole('hole')).toBe('ok')
    expect(checkLineRole('yards:unassigned')).toBe('ok')
    expect(checkLineRole(`yards:${UUID}`)).toBe('ok')
    expect(checkLineRole('yards:abc')).toBe('role_unknown')
    expect(checkLineRole('score:2')).toBe('ok')
    expect(checkLineRole('score:5')).toBe('player_out_of_range')
    expect(checkLineRole('foo')).toBe('role_unknown')
    expect(checkLineRole('foo:1')).toBe('role_unknown')
  })

  it('checks position roles and field keys', () => {
    expect(checkPositionRole('h18')).toBe('ok')
    expect(checkPositionRole('h19')).toBe('role_unknown')
    expect(checkFieldKey('date')).toBe('ok')
    expect(checkFieldKey('custom:my-field')).toBe('ok')
    expect(checkFieldKey('custom:Bad')).toBe('role_unknown')
    expect(checkFieldKey('player_signature:3')).toBe('ok')
    expect(checkFieldKey('hcp:0')).toBe('player_out_of_range')
    expect(checkFieldKey('zzz')).toBe('role_unknown')
  })

  it('parses roles', () => {
    expect(parseRole('score:2')).toEqual({ base: 'score', arg: '2' })
    expect(parseRole('hole')).toEqual({ base: 'hole', arg: null })
    expect(parseRole('yards:a:b')).toEqual({ base: 'yards', arg: 'a:b' })
  })
})

describe('overlap', () => {
  it('computes intersection and IoU', () => {
    const a = { x: 0, y: 0, w: 0.5, h: 0.5 }
    const b = { x: 0.25, y: 0.25, w: 0.5, h: 0.5 }
    expect(intersectionArea(a, b)).toBeCloseTo(0.0625, 6)
    expect(iou(a, b)).toBeCloseTo(0.0625 / 0.4375, 6)
    expect(intersectionArea(a, { x: 0.6, y: 0.6, w: 0.1, h: 0.1 })).toBe(0)
    expect(iou({ x: 0, y: 0, w: 0, h: 0 }, { x: 0, y: 0, w: 0, h: 0 })).toBe(0)
  })
})

describe('validateDefinition', () => {
  it('accepts a valid definition', () => {
    const defn: TemplateDefinition = {
      schema_version: 1,
      fields: [{ id: 'f1', key: 'date', type: 'date', box: { x: 0.7, y: 0.04, w: 0.2, h: 0.04 } }],
      grids: [nineHoleGrid('g1', 1), { ...nineHoleGrid('g2', 10), box: { x: 0.05, y: 0.5, w: 0.9, h: 0.3 } }]
    }
    expect(validateDefinition(defn)).toEqual([])
  })

  it('reports every error code with a path', () => {
    const bad: TemplateDefinition = {
      schema_version: 1,
      fields: [
        { id: 'f1', key: 'date', type: 'date', box: { x: 0.9, y: 0, w: 0.2, h: 0.1 } },
        { id: 'f2', key: 'nope', type: 'text', box: { x: 0.9, y: 0, w: 0.15, h: 0.1 } }
      ],
      grids: [
        {
          id: 'g1',
          orientation: 'holes_across',
          box: { x: -0.1, y: 0, w: 0.5, h: 0.5 },
          row_dividers: [0, 0.6, 0.5, 1],
          col_dividers: [0.1, 1],
          lines: ['score:1', 'score:9', 'bogus'],
          positions: ['h1', 'h99']
        }
      ]
    }
    const codes = validateDefinition(bad).map((e) => `${e.code}@${e.path}`)
    expect(codes).toContain('box_out_of_bounds@grids[0].box')
    expect(codes).toContain('dividers_invalid@grids[0].row_dividers')
    expect(codes).toContain('dividers_invalid@grids[0].col_dividers')
    expect(codes).toContain('player_out_of_range@grids[0].lines[1]')
    expect(codes).toContain('role_unknown@grids[0].lines[2]')
    expect(codes).toContain('role_unknown@grids[0].positions[1]')
    expect(codes).toContain('too_few_holes@grids[0].lines[0]')
    expect(codes).toContain('box_out_of_bounds@fields[0].box')
    expect(codes).toContain('role_unknown@fields[1].key')
    expect(codes).toContain('fields_overlap@fields[1].box')
  })

  it('detects role-count mismatches and duplicate holes across grids', () => {
    const defn: TemplateDefinition = {
      schema_version: 1,
      fields: [],
      grids: [nineHoleGrid('g1', 1), { ...nineHoleGrid('g2', 1), lines: ['hole', 'score:1', 'ignore'] }]
    }
    const codes = validateDefinition(defn).map((e) => e.code)
    expect(codes).toContain('roles_count_mismatch')
    expect(codes).toContain('duplicate_hole')
  })
})

describe('helpers', () => {
  it('generates unique ids', () => {
    expect(nextId('g', [])).toBe('g1')
    expect(nextId('g', ['g1', 'g2'])).toBe('g3')
  })

  it('creates an empty definition', () => {
    expect(emptyDefinition()).toEqual({ schema_version: 1, fields: [], grids: [] })
  })

  it('computes polygon bounds, padding and pixels', () => {
    const box = polygonBounds([
      [0.4, 0.4],
      [0.5, 0.4],
      [0.5, 0.5],
      [0.4, 0.5]
    ])
    expect(box.x).toBe(0.4)
    expect(box.w).toBeCloseTo(0.1, 9)
    const padded = paddedBox(box)
    expect(padded.x).toBeCloseTo(0.37, 9)
    expect(padded.w).toBeCloseTo(0.16, 9)
    const edge = paddedBox({ x: 0, y: 0.95, w: 0.1, h: 0.05 })
    expect(edge.x).toBe(0)
    expect(edge.y + edge.h).toBeCloseTo(1, 9)
    const polygon = boxToPolygon({ x: 0.1, y: 0.2, w: 0.3, h: 0.4 })
    expect(polygon).toHaveLength(4)
    expect(polygon[2]?.[0]).toBeCloseTo(0.4, 9)
    expect(polygon[2]?.[1]).toBeCloseTo(0.6, 9)
    expect(toPixels([[0.5, 0.25]], 200, 100)).toEqual([100, 25])
  })

  it('builds a 3× zoomed crop view, shrunk to the max width', () => {
    const small = cropView(
      [
        [0.4, 0.4],
        [0.5, 0.4],
        [0.5, 0.5],
        [0.4, 0.5]
      ],
      1000,
      1000
    )
    expect(small).toEqual({
      width: 480,
      height: 480,
      backgroundWidth: 3000,
      backgroundHeight: 3000,
      offsetX: 1110,
      offsetY: 1110
    })
    const wide = cropView(
      [
        [0.2, 0.4],
        [0.7, 0.4],
        [0.7, 0.5],
        [0.2, 0.5]
      ],
      1000,
      1000
    )
    expect(wide.width).toBe(480)
    expect(wide.backgroundWidth).toBe(600)
  })

  it('zooms around the pointer and clamps the scale', () => {
    const out = zoomAt(1, { x: 0, y: 0 }, { x: 100, y: 100 }, 1)
    expect(out.scale).toBeCloseTo(1 / 1.1, 9)
    expect(out.position.x).toBeCloseTo(100 - 100 / 1.1, 9)
    const zoomIn = zoomAt(1, { x: 0, y: 0 }, { x: 100, y: 100 }, -1)
    expect(zoomIn.scale).toBeCloseTo(1.1, 9)
    expect(zoomIn.position.x).toBeCloseTo(-10, 9)
    expect(zoomAt(8, { x: 0, y: 0 }, { x: 0, y: 0 }, -1).scale).toBe(8)
  })
})
