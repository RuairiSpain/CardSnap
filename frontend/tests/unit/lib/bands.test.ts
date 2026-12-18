import { describe, expect, it } from 'vitest'
import { BAND_ALPHA, BAND_COLORS, BAND_GLYPH, bandFill, hexToRgba } from '@/lib/bands'

describe('bands', () => {
  it('uses the spec colours, alphas and glyphs', () => {
    expect(BAND_COLORS).toEqual({ green: '#2E7D32', amber: '#F9A825', red: '#C62828' })
    expect(BAND_ALPHA).toEqual({ green: 0.25, amber: 0.35, red: 0.4 })
    expect(BAND_GLYPH).toEqual({ green: '✓', amber: '!', red: '✕' })
  })

  it('builds rgba fills', () => {
    expect(hexToRgba('#2E7D32', 0.25)).toBe('rgba(46, 125, 50, 0.25)')
    expect(bandFill('red')).toBe('rgba(198, 40, 40, 0.4)')
    expect(bandFill('amber')).toBe('rgba(249, 168, 37, 0.35)')
  })
})
