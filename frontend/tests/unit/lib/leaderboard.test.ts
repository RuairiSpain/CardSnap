import { describe, expect, it } from 'vitest'
import {
  basisFor,
  boardColumn,
  COUNTBACK_KEYS,
  countbackEntries,
  defaultType,
  formatScore,
  isRanked,
  LEADERBOARD_TYPES,
  primaryColumn,
  primaryScore
} from '@/lib/leaderboard'
import { makeRow } from '../../fixtures'

describe('leaderboard helpers', () => {
  it('lists count-back steps in order, skipping missing ones', () => {
    expect(COUNTBACK_KEYS).toEqual(['last9', 'last6', 'last3', 'last1'])
    expect(countbackEntries(null)).toEqual([])
    expect(countbackEntries({ last9: '35.5', last6: 14, last3: null, last1: 2 })).toEqual([
      { key: 'last9', value: '35.5' },
      { key: 'last6', value: '14' },
      { key: 'last1', value: '2' }
    ])
  })

  it('picks the ranking column for each format', () => {
    expect(primaryColumn('stableford', 'net')).toBe('points')
    expect(primaryColumn('par_bogey', 'gross')).toBe('par_bogey')
    expect(primaryColumn('stroke', 'net')).toBe('net')
    expect(primaryColumn('stroke', 'gross')).toBe('gross')
    expect(primaryScore(makeRow(), 'points')).toBe(38)
  })

  it('formats scores, signing par/bogey results', () => {
    expect(formatScore(null, 'net')).toBe('–')
    expect(formatScore(72, 'net')).toBe('72')
    expect(formatScore(2, 'par_bogey')).toBe('+2')
    expect(formatScore(-1, 'par_bogey')).toBe('−1')
    expect(formatScore(0, 'par_bogey')).toBe('0')
  })

  it('knows NR/DQ rows are unranked', () => {
    expect(isRanked(makeRow())).toBe(true)
    expect(isRanked(makeRow({ position: null, position_label: 'NR' }))).toBe(false)
  })
})

describe('scratch and handicap boards', () => {
  it('maps board types to scoring bases and ranking columns', () => {
    expect(LEADERBOARD_TYPES).toEqual(['scratch', 'handicap'])
    expect(basisFor('scratch')).toBe('gross')
    expect(basisFor('handicap')).toBe('net')
    expect(defaultType('gross')).toBe('scratch')
    expect(defaultType('net')).toBe('handicap')
    expect(boardColumn('stroke', 'scratch')).toBe('gross')
    expect(boardColumn('stroke', 'handicap')).toBe('net')
    expect(boardColumn('stableford', 'scratch')).toBe('points')
    expect(boardColumn('par_bogey', 'handicap')).toBe('par_bogey')
  })
})
