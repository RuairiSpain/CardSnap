/** Image sizing and encoding helpers (SPEC FR-4.2). The sizing maths is pure; canvas work is thin. */

export const MAX_UPLOAD_SIDE = 2000
export const JPEG_QUALITY = 0.85
export const MAX_UPLOAD_BYTES = 10_485_760

export interface Size {
  width: number
  height: number
}

/** Scale (width, height) so the longest side is at most `maxSide`, never upscaling. */
export function fitWithin(width: number, height: number, maxSide: number): Size {
  if (width <= 0 || height <= 0) {
    throw new RangeError('invalid image size')
  }
  const longest = Math.max(width, height)
  if (longest <= maxSide) {
    return { width, height }
  }
  const scale = maxSide / longest
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale))
  }
}

export type DrawableSource = CanvasImageSource & { width?: number; height?: number }

export function sourceSize(source: DrawableSource): Size {
  const video = source as HTMLVideoElement
  if (typeof video.videoWidth === 'number' && video.videoWidth > 0) {
    return { width: video.videoWidth, height: video.videoHeight }
  }
  const img = source as HTMLImageElement
  if (typeof img.naturalWidth === 'number' && img.naturalWidth > 0) {
    return { width: img.naturalWidth, height: img.naturalHeight }
  }
  return { width: Number(source.width), height: Number(source.height) }
}

export function createCanvas(size: Size): HTMLCanvasElement {
  const canvas = document.createElement('canvas')
  canvas.width = size.width
  canvas.height = size.height
  return canvas
}

function context2d(canvas: HTMLCanvasElement): CanvasRenderingContext2D {
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    throw new Error('canvas_unsupported')
  }
  return ctx
}

export function drawScaled(source: DrawableSource, maxSide: number): HTMLCanvasElement {
  const original = sourceSize(source)
  const target = fitWithin(original.width, original.height, maxSide)
  const canvas = createCanvas(target)
  context2d(canvas).drawImage(source, 0, 0, target.width, target.height)
  return canvas
}

export function canvasToJpeg(canvas: HTMLCanvasElement, quality = JPEG_QUALITY): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) {
          resolve(blob)
        } else {
          reject(new Error('encode_failed'))
        }
      },
      'image/jpeg',
      quality
    )
  })
}

export interface PreparedImage {
  blob: Blob
  width: number
  height: number
  analysis: ImageData
}

/** Resize to ≤ 2000 px JPEG q0.85 and produce a ≤ 512 px copy for quality analysis. */
export async function prepareImage(source: DrawableSource): Promise<PreparedImage> {
  const full = drawScaled(source, MAX_UPLOAD_SIDE)
  const blob = await canvasToJpeg(full)
  const small = drawScaled(full, 512)
  const analysis = context2d(small).getImageData(0, 0, small.width, small.height)
  return { blob, width: full.width, height: full.height, analysis }
}

export function loadImageFromBlob(blob: Blob): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob)
    const img = new Image()
    img.onload = () => {
      URL.revokeObjectURL(url)
      resolve(img)
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('image_load_failed'))
    }
    img.src = url
  })
}
