import { describe, expect, it } from 'vitest'
import { blankTee, defaultHoles, isPermutation, teeToWrite, totalLength, validateHoles, validateTee } from '@/lib/course'
import { makeCourse, makeTee } from '../../fixtures'

const twoHoleCourse = { holes: defaultHoles(9).slice(0, 2), tees: [] }

describe('holes', () => {
  it('creates default holes with par 4 and SI 1..n', () => {
    const holes = defaultHoles(9)
    expect(holes).toHaveLength(9)
    expect(holes[8]).toEqual({ number: 9, par: 4, stroke_index: 9 })
  })

  it('checks permutations', () => {
    expect(isPermutation([2, 1, 3], 3)).toBe(true)
    expect(isPermutation([1, 1, 3], 3)).toBe(false)
    expect(isPermutation([1, 2], 3)).toBe(false)
  })

  it('validates holes', () => {
    expect(validateHoles(defaultHoles(9), 9)).toEqual([])
    const bad = defaultHoles(9).map((h, i) => (i === 0 ? { ...h, par: 7, stroke_index: 2 } : h))
    expect(validateHoles(bad, 9)).toEqual(['par_range', 'si_not_permutation'])
    expect(validateHoles(defaultHoles(9), 18)).toContain('count_mismatch')
    expect(validateHoles([{ number: 1, par: 4.5, stroke_index: 1 }], 1)).toEqual(['par_range'])
  })
})

describe('tees', () => {
  it('accepts a valid tee', () => {
    expect(validateTee(teeToWrite(makeTee()), twoHoleCourse)).toEqual([])
  })

  it('reports field errors', () => {
    const tee = {
      ...teeToWrite(makeTee()),
      name: ' ',
      colour: 'white',
      course_rating: 95,
      slope_rating: 50,
      front9_course_rating: 50,
      back9_slope_rating: 200,
      holes: [
        { number: 1, length: 1200, par_override: 7, stroke_index_override: 1 },
        { number: 2, length: 300, par_override: null, stroke_index_override: 1 }
      ]
    }
    expect(validateTee(tee, twoHoleCourse)).toEqual([
      { field: 'name', code: 'required' },
      { field: 'colour', code: 'colour' },
      { field: 'course_rating', code: 'range' },
      { field: 'slope_rating', code: 'range' },
      { field: 'front9_course_rating', code: 'range' },
      { field: 'back9_slope_rating', code: 'range' },
      { field: 'holes[0].length', code: 'range' },
      { field: 'holes[0].par_override', code: 'range' },
      { field: 'holes', code: 'si_not_permutation' }
    ])
  })

  it('treats a NaN rating as out of range and missing holes as SI 0', () => {
    const tee = { ...teeToWrite(makeTee()), course_rating: Number.NaN, holes: [] }
    const codes = validateTee(tee, twoHoleCourse).map((e) => e.field)
    expect(codes).toEqual(['course_rating', 'holes'])
    const extra = { ...teeToWrite(makeTee()), holes: [...teeToWrite(makeTee()).holes, { number: 3, length: 1, par_override: null, stroke_index_override: null }] }
    expect(validateTee(extra, twoHoleCourse).map((e) => e.field)).toEqual(['holes'])
  })

  it('builds a blank tee from the course', () => {
    const tee = blankTee(makeCourse(), 'metres')
    expect(tee.length_unit).toBe('metres')
    expect(tee.sort_order).toBe(1)
    expect(tee.holes).toHaveLength(18)
    expect(tee.holes[0]).toEqual({ number: 1, length: 0, par_override: null, stroke_index_override: null })
  })

  it('converts a tee to its write shape and sums lengths', () => {
    const write = teeToWrite(makeTee())
    expect(Object.keys(write)).not.toContain('par')
    expect(write.holes[0]).toEqual({ number: 1, length: 400, par_override: null, stroke_index_override: null })
    expect(totalLength(write.holes)).toBe(800)
  })
})
