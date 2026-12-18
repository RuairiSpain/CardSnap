import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'

export function useOnline(onOnline?: () => void): Ref<boolean> {
  const online = ref(navigator.onLine !== false)
  const up = (): void => {
    online.value = true
    onOnline?.()
  }
  const down = (): void => {
    online.value = false
  }
  onMounted(() => {
    window.addEventListener('online', up)
    window.addEventListener('offline', down)
  })
  onBeforeUnmount(() => {
    window.removeEventListener('online', up)
    window.removeEventListener('offline', down)
  })
  return online
}
