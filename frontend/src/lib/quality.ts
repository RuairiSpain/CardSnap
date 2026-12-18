/** Client-side image quality checks (SPEC FR-4.2). Pure functions over RGBA pixel buffers. */

export const BLUR_WARN_THRESHOLD = 60
export const GLARE_WARN_RATIO = 0.02
export const GLARE_LUMINANCE = 250
export const QUALITY_ANALYSIS_MAX_SIDE = 512

export type PixelBuffer = ArrayLike<number>

export interface QualityResult {
  blurScore: number
  glareRatio: number
  blurry: boolean
  glare: boolean
}

/** Rec. 601 luma, as used by most grayscale conversions. */
export function luminance(r: number, g: number, b: number): number {
  return 0.299 * r + 0.587 * g + 0.114 * b
}

export function toGrayscale(rgba: PixelBuffer, width: number, height: number): Float64Array {
  const n = width * height
  if (rgba.length < n * 4) {
    throw new RangeError('pixel buffer too small')
  }
  const gray = new Float64Array(n)
  for (let i = 0; i < n; i++) {
    const o = i * 4
    gray[i] = luminance(rgba[o] as number, rgba[o + 1] as number, rgba[o + 2] as number)
  }
  return gray
}

/**
 * Variance of the 4-neighbour Laplacian (kernel [0 1 0; 1 -4 1; 0 1 0]) over interior pixels.
 * Higher values mean sharper images. Images smaller than 3×3 have no interior and return 0.
 */
export function laplacianVariance(gray: ArrayLike<number>, width: number, height: number): number {
  if (width < 3 || height < 3) {
    return 0
  }
  let sum = 0
  let sumSq = 0
  let count = 0
  for (let y = 1; y < height - 1; y++) {
    const row = y * width
    for (let x = 1; x < width - 1; x++) {
      const i = row + x
      const lap =
        (gray[i - width] as number) +
        (gray[i + width] as number) +
        (gray[i - 1] as number) +
        (gray[i + 1] as number) -
        4 * (gray[i] as number)
      sum += lap
      sumSq += lap * lap
      count++
    }
  }
  const mean = sum / count
  return sumSq / count - mean * mean
}

/** Fraction of pixels whose luminance is ≥ 250. */
export function glareRatio(rgba: PixelBuffer, width: number, height: number): number {
  const n = width * height
  if (n === 0) {
    return 0
  }
  let bright = 0
  for (let i = 0; i < n; i++) {
    const o = i * 4
    if (luminance(rgba[o] as number, rgba[o + 1] as number, rgba[o + 2] as number) >= GLARE_LUMINANCE) {
      bright++
    }
  }
  return bright / n
}

export function assessQuality(rgba: PixelBuffer, width: number, height: number): QualityResult {
  const gray = toGrayscale(rgba, width, height)
  const blurScore = laplacianVariance(gray, width, height)
  const glare = glareRatio(rgba, width, height)
  return {
    blurScore,
    glareRatio: glare,
    blurry: blurScore < BLUR_WARN_THRESHOLD,
    glare: glare > GLARE_WARN_RATIO
  }
}
