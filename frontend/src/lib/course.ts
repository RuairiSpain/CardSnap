/** Course and tee validation mirroring API §5 so the editor can flag problems before saving. */
import type { Course, CourseHole, LengthUnit, Tee, TeeHoleWrite, TeeWrite } from '../api/types'

export function defaultHoles(count: 9 | 18): CourseHole[] {
  return Array.from({ length: count }, (_, i) => ({ number: i + 1, par: 4, stroke_index: i + 1 }))
}

export function isPermutation(values: number[], n: number): boolean {
  if (values.length !== n) {
    return false
  }
  const sorted = values.slice().sort((a, b) => a - b)
  return sorted.every((v, i) => v === i + 1)
}

export type HoleError = 'par_range' | 'si_not_permutation' | 'count_mismatch'

export function validateHoles(holes: CourseHole[], holesCount: number): HoleError[] {
  const errors: HoleError[] = []
  if (holes.length !== holesCount) {
    errors.push('count_mismatch')
  }
  if (holes.some((h) => !Number.isInteger(h.par) || h.par < 3 || h.par > 6)) {
    errors.push('par_range')
  }
  if (!isPermutation(holes.map((h) => h.stroke_index), holesCount)) {
    errors.push('si_not_permutation')
  }
  return errors
}

export interface TeeFieldError {
  field: string
  code: 'required' | 'range' | 'colour' | 'si_not_permutation'
}

function inRange(value: number | null, min: number, max: number): boolean {
  return value === null || (Number.isFinite(value) && value >= min && value <= max)
}

export function validateTee(tee: TeeWrite, course: Pick<Course, 'holes'>): TeeFieldError[] {
  const errors: TeeFieldError[] = []
  if (!tee.name.trim()) {
    errors.push({ field: 'name', code: 'required' })
  }
  if (!/^#[0-9A-Fa-f]{6}$/.test(tee.colour)) {
    errors.push({ field: 'colour', code: 'colour' })
  }
  if (!inRange(tee.course_rating, 20, 90)) {
    errors.push({ field: 'course_rating', code: 'range' })
  }
  if (!inRange(tee.slope_rating, 55, 155)) {
    errors.push({ field: 'slope_rating', code: 'range' })
  }
  for (const half of ['front9', 'back9'] as const) {
    if (!inRange(tee[`${half}_course_rating`], 10, 45)) {
      errors.push({ field: `${half}_course_rating`, code: 'range' })
    }
    if (!inRange(tee[`${half}_slope_rating`], 55, 155)) {
      errors.push({ field: `${half}_slope_rating`, code: 'range' })
    }
  }
  tee.holes.forEach((hole, i) => {
    if (!inRange(hole.length, 0, 999)) {
      errors.push({ field: `holes[${i}].length`, code: 'range' })
    }
    if (hole.par_override !== null && !inRange(hole.par_override, 3, 6)) {
      errors.push({ field: `holes[${i}].par_override`, code: 'range' })
    }
  })
  const effectiveSi = tee.holes.map((h, i) => h.stroke_index_override ?? course.holes[i]?.stroke_index ?? 0)
  if (!isPermutation(effectiveSi, course.holes.length)) {
    errors.push({ field: 'holes', code: 'si_not_permutation' })
  }
  return errors
}

export function blankTee(course: Pick<Course, 'holes' | 'tees'>, unit: LengthUnit): TeeWrite {
  return {
    name: '',
    colour: '#FFFFFF',
    gender: 'any',
    course_rating: 72,
    slope_rating: 113,
    front9_course_rating: null,
    front9_slope_rating: null,
    back9_course_rating: null,
    back9_slope_rating: null,
    length_unit: unit,
    sort_order: course.tees.length,
    holes: course.holes.map(
      (h): TeeHoleWrite => ({ number: h.number, length: 0, par_override: null, stroke_index_override: null })
    )
  }
}

export function teeToWrite(tee: Tee): TeeWrite {
  return {
    name: tee.name,
    colour: tee.colour,
    gender: tee.gender,
    course_rating: tee.course_rating,
    slope_rating: tee.slope_rating,
    front9_course_rating: tee.front9_course_rating,
    front9_slope_rating: tee.front9_slope_rating,
    back9_course_rating: tee.back9_course_rating,
    back9_slope_rating: tee.back9_slope_rating,
    length_unit: tee.length_unit,
    sort_order: tee.sort_order,
    holes: tee.holes.map((h) => ({
      number: h.number,
      length: h.length,
      par_override: h.par_override,
      stroke_index_override: h.stroke_index_override
    }))
  }
}

export function totalLength(holes: { length: number }[]): number {
  return holes.reduce((sum, h) => sum + h.length, 0)
}
