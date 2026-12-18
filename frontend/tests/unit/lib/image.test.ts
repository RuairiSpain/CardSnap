import { afterEach, describe, expect, it, vi } from 'vitest'
import { canvasToJpeg, createCanvas, drawScaled, loadImageFromBlob, prepareImage, sourceSize } from '@/lib/image'

function fakeContext() {
  return {
    drawImage: vi.fn(),
    getImageData: vi.fn((_x: number, _y: number, w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4), width: w, height: h }))
  }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('image helpers', () => {
  it('reads sizes from video, image and canvas sources', () => {
    expect(sourceSize({ videoWidth: 1920, videoHeight: 1080 } as never)).toEqual({ width: 1920, height: 1080 })
    expect(sourceSize({ videoWidth: 0, naturalWidth: 800, naturalHeight: 600 } as never)).toEqual({ width: 800, height: 600 })
    expect(sourceSize({ width: 300, height: 200 } as never)).toEqual({ width: 300, height: 200 })
  })

  it('creates canvases of a given size', () => {
    const canvas = createCanvas({ width: 10, height: 5 })
    expect(canvas.width).toBe(10)
    expect(canvas.height).toBe(5)
  })

  it('draws a source scaled to fit', () => {
    const ctx = fakeContext()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as never)
    const canvas = drawScaled({ width: 4000, height: 2500 } as never, 2000)
    expect(canvas.width).toBe(2000)
    expect(canvas.height).toBe(1250)
    expect(ctx.drawImage).toHaveBeenCalled()
  })

  it('throws when 2D canvas is unavailable', () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    expect(() => drawScaled({ width: 10, height: 10 } as never, 100)).toThrow('canvas_unsupported')
  })

  it('encodes JPEG and reports encoding failures', async () => {
    const blob = new Blob(['x'], { type: 'image/jpeg' })
    const ok = { toBlob: (cb: (b: Blob | null) => void, type: string, q: number) => {
      expect(type).toBe('image/jpeg')
      expect(q).toBe(0.85)
      cb(blob)
    } }
    await expect(canvasToJpeg(ok as never)).resolves.toBe(blob)
    const bad = { toBlob: (cb: (b: Blob | null) => void) => cb(null) }
    await expect(canvasToJpeg(bad as never)).rejects.toThrow('encode_failed')
  })

  it('prepares a resized JPEG and an analysis copy', async () => {
    const ctx = fakeContext()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (cb: BlobCallback) {
      cb(new Blob(['jpeg'], { type: 'image/jpeg' }))
    })
    const prepared = await prepareImage({ width: 4000, height: 2500 } as never)
    expect(prepared.width).toBe(2000)
    expect(prepared.height).toBe(1250)
    expect(prepared.analysis.width).toBe(512)
    expect(prepared.analysis.height).toBe(320)
  })

  it('loads an image from a blob and revokes the object URL', async () => {
    const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x')
    const original = window.Image
    let created: HTMLImageElement | null = null
    class FakeImage {
      onload: (() => void) | null = null
      onerror: (() => void) | null = null
      set src(_v: string) {
        created = this as unknown as HTMLImageElement
        queueMicrotask(() => this.onload?.())
      }
    }
    ;(window as unknown as { Image: unknown }).Image = FakeImage
    await expect(loadImageFromBlob(new Blob(['x']))).resolves.toBe(created as unknown as HTMLImageElement)
    expect(revoke).toHaveBeenCalledWith('blob:x')
    class BrokenImage extends FakeImage {
      override set src(_v: string) {
        queueMicrotask(() => this.onerror?.())
      }
    }
    ;(window as unknown as { Image: unknown }).Image = BrokenImage
    await expect(loadImageFromBlob(new Blob(['x']))).rejects.toThrow('image_load_failed')
    ;(window as unknown as { Image: unknown }).Image = original
  })
})
