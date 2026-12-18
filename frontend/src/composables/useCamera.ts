/** Rear camera via getUserMedia (FR-4.1). Falls back to a file input when unsupported or denied. */
import { onBeforeUnmount, ref } from 'vue'

export type CameraError = 'camera_unsupported' | 'camera_denied' | 'camera_failed'

export function cameraSupported(): boolean {
  return typeof navigator.mediaDevices?.getUserMedia === 'function'
}

export function useCamera() {
  const stream = ref<MediaStream | null>(null)
  const error = ref<CameraError | null>(null)
  const starting = ref(false)
  const supported = cameraSupported()

  async function start(video: HTMLVideoElement): Promise<boolean> {
    if (!supported) {
      error.value = 'camera_unsupported'
      return false
    }
    starting.value = true
    error.value = null
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 2560 }, height: { ideal: 1600 } },
        audio: false
      })
      stream.value = media
      video.srcObject = media
      await video.play()
      return true
    } catch (cause) {
      const name = cause instanceof Error ? cause.name : ''
      error.value = name === 'NotAllowedError' || name === 'SecurityError' ? 'camera_denied' : 'camera_failed'
      return false
    } finally {
      starting.value = false
    }
  }

  function stop(): void {
    stream.value?.getTracks().forEach((track) => track.stop())
    stream.value = null
  }

  onBeforeUnmount(stop)

  return { stream, error, starting, supported, start, stop }
}
