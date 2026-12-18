/** Confidence band colours (FR-5.1) and non-colour glyphs for colour-blind users (NFR-8). */
import type { ConfidenceBand } from '../api/types'

export const BAND_COLORS: Record<ConfidenceBand, string> = {
  green: '#2E7D32',
  amber: '#F9A825',
  red: '#C62828'
}

export const BAND_ALPHA: Record<ConfidenceBand, number> = {
  green: 0.25,
  amber: 0.35,
  red: 0.4
}

export const BAND_GLYPH: Record<ConfidenceBand, string> = {
  green: '✓',
  amber: '!',
  red: '✕'
}

export function hexToRgba(hex: string, alpha: number): string {
  const value = hex.replace('#', '')
  const r = parseInt(value.slice(0, 2), 16)
  const g = parseInt(value.slice(2, 4), 16)
  const b = parseInt(value.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

export function bandFill(band: ConfidenceBand): string {
  return hexToRgba(BAND_COLORS[band], BAND_ALPHA[band])
}
