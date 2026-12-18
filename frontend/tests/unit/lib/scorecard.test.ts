import { describe, expect, it } from 'vitest'
import { formatToPar, scoreClass, splitNines, strokeDots, thruLabel } from '@/lib/scorecard'

describe('scorecard helpers', () => {
  it('draws strokes received as dots', () => {
    expect(strokeDots(0)).toBe('')
    expect(strokeDots(1)).toBe('•')
    expect(strokeDots(3)).toBe('•••')
    expect(strokeDots(4)).toBe('4•')
    expect(strokeDots(-1)).toBe('+1')
  })

  it('classifies scores against par', () => {
    expect(scoreClass(null, 4)).toBe('none')
    expect(scoreClass(2, 4)).toBe('eagle')
    expect(scoreClass(1, 4)).toBe('eagle')
    expect(scoreClass(3, 4)).toBe('birdie')
    expect(scoreClass(4, 4)).toBe('par')
    expect(scoreClass(5, 4)).toBe('bogey')
    expect(scoreClass(7, 4)).toBe('double')
  })

  it('formats score to par', () => {
    expect(formatToPar(null)).toBe('–')
    expect(formatToPar(undefined)).toBe('–')
    expect(formatToPar(0)).toBe('E')
    expect(formatToPar(3)).toBe('+3')
    expect(formatToPar(-2)).toBe('−2')
  })

  it('labels thru for cards in progress, F for finished cards', () => {
    expect(thruLabel({ in_progress: true, thru: 7, status: 'ok', position: 1 })).toBe('7')
    expect(thruLabel({ in_progress: true, thru: null, status: 'ok', position: null })).toBe('0')
    expect(thruLabel({ in_progress: false, thru: null, status: 'ok', position: 2 })).toBe('F')
    expect(thruLabel({ in_progress: undefined, thru: null, status: 'ok', position: null })).toBe('')
    expect(thruLabel({ in_progress: false, thru: null, status: 'disqualified', position: null })).toBe('')
  })

  it('splits holes into nines', () => {
    const holes = [1, 9, 10, 18].map((hole) => ({ hole }))
    expect(splitNines(holes)).toEqual({ out: [{ hole: 1 }, { hole: 9 }], in: [{ hole: 10 }, { hole: 18 }] })
  })
})
