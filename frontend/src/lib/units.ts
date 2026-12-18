import type { LengthUnit } from '../api/types'

export const METRES_PER_YARD = 0.9144

export function yardsToMetres(yards: number): number {
  return Math.round(yards * METRES_PER_YARD)
}

export function metresToYards(metres: number): number {
  return Math.round(metres / METRES_PER_YARD)
}

/** Convert a length entered in `from` units to `to` units for display (SPEC §6.2, rounded to integer). */
export function convertLength(value: number, from: LengthUnit, to: LengthUnit): number {
  if (from === to) {
    return Math.round(value)
  }
  return from === 'yards' ? yardsToMetres(value) : metresToYards(value)
}
