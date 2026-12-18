import { describe, expect, it } from 'vitest'
import { nextPosition } from '@/lib/keyboardGrid'

describe('nextPosition', () => {
  it('returns null for an empty grid or unknown keys', () => {
    expect(nextPosition({ row: 0, col: 0 }, { key: 'Tab' }, 0, 5)).toBeNull()
    expect(nextPosition({ row: 0, col: 0 }, { key: 'Tab' }, 2, 0)).toBeNull()
    expect(nextPosition({ row: 0, col: 0 }, { key: 'a' }, 2, 2)).toBeNull()
  })

  it('moves along holes with Tab and wraps to the next player', () => {
    expect(nextPosition({ row: 0, col: 0 }, { key: 'Tab' }, 2, 3)).toEqual({ row: 0, col: 1 })
    expect(nextPosition({ row: 0, col: 2 }, { key: 'Tab' }, 2, 3)).toEqual({ row: 1, col: 0 })
    expect(nextPosition({ row: 1, col: 2 }, { key: 'Tab' }, 2, 3)).toBeNull()
  })

  it('moves backwards with Shift+Tab', () => {
    expect(nextPosition({ row: 1, col: 0 }, { key: 'Tab', shiftKey: true }, 2, 3)).toEqual({ row: 0, col: 2 })
    expect(nextPosition({ row: 0, col: 0 }, { key: 'Tab', shiftKey: true }, 2, 3)).toBeNull()
  })

  it('moves to the next player at the same hole with Enter', () => {
    expect(nextPosition({ row: 0, col: 1 }, { key: 'Enter' }, 2, 3)).toEqual({ row: 1, col: 1 })
    expect(nextPosition({ row: 1, col: 1 }, { key: 'Enter' }, 2, 3)).toEqual({ row: 0, col: 2 })
    expect(nextPosition({ row: 1, col: 2 }, { key: 'Enter' }, 2, 3)).toBeNull()
  })

  it('moves with arrows and clamps at the edges', () => {
    expect(nextPosition({ row: 0, col: 0 }, { key: 'ArrowUp' }, 2, 3)).toEqual({ row: 0, col: 0 })
    expect(nextPosition({ row: 0, col: 0 }, { key: 'ArrowDown' }, 2, 3)).toEqual({ row: 1, col: 0 })
    expect(nextPosition({ row: 1, col: 0 }, { key: 'ArrowDown' }, 2, 3)).toEqual({ row: 1, col: 0 })
    expect(nextPosition({ row: 0, col: 0 }, { key: 'ArrowLeft' }, 2, 3)).toEqual({ row: 0, col: 0 })
    expect(nextPosition({ row: 0, col: 2 }, { key: 'ArrowRight' }, 2, 3)).toEqual({ row: 0, col: 2 })
    expect(nextPosition({ row: 1, col: 1 }, { key: 'ArrowUp' }, 2, 3)).toEqual({ row: 0, col: 1 })
    expect(nextPosition({ row: 0, col: 1 }, { key: 'ArrowRight' }, 2, 3)).toEqual({ row: 0, col: 2 })
    expect(nextPosition({ row: 0, col: 1 }, { key: 'ArrowLeft' }, 2, 3)).toEqual({ row: 0, col: 0 })
  })
})
