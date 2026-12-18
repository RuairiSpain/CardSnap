/** Resize a captured frame/file and run the blur and glare checks (FR-4.2). */
import { ref } from 'vue'
import { loadImageFromBlob, prepareImage, type DrawableSource, type PreparedImage } from '../lib/image'
import { assessQuality, type QualityResult } from '../lib/quality'

export interface AnalyzedCapture extends PreparedImage {
  quality: QualityResult
  previewUrl: string
}

export function useImageQuality() {
  const busy = ref(false)
  const error = ref<string | null>(null)

  async function analyze(source: DrawableSource | Blob): Promise<AnalyzedCapture | null> {
    busy.value = true
    error.value = null
    try {
      const drawable = source instanceof Blob ? await loadImageFromBlob(source) : source
      const prepared = await prepareImage(drawable)
      const { data, width, height } = prepared.analysis
      return {
        ...prepared,
        quality: assessQuality(data, width, height),
        previewUrl: URL.createObjectURL(prepared.blob)
      }
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : 'image_load_failed'
      return null
    } finally {
      busy.value = false
    }
  }

  return { busy, error, analyze }
}
