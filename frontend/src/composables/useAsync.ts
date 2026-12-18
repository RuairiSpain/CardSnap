/** Loading/error state for a view action, with API error translation (errors.<code>). */
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { errorMessage, errorRequestId } from '../i18n/errors'
import { useUiStore } from '../stores/ui'

export function useErrorText() {
  const { t, te } = useI18n()
  return {
    message: (error: unknown) => errorMessage(error, { t: (k, p) => t(k, p ?? {}), te: (k) => te(k) }),
    requestId: errorRequestId
  }
}

export function useAsync() {
  const loading = ref(false)
  const error = ref<unknown>(null)
  const errors = useErrorText()
  const ui = useUiStore()

  async function run<T>(fn: () => Promise<T>, options: { toast?: boolean; success?: string } = {}): Promise<T | undefined> {
    loading.value = true
    error.value = null
    try {
      const result = await fn()
      if (options.success) {
        ui.notify(options.success, 'success')
      }
      return result
    } catch (cause) {
      error.value = cause
      if (options.toast) {
        ui.notifyText(errors.message(cause), 'error', errors.requestId(cause))
      }
      return undefined
    } finally {
      loading.value = false
    }
  }

  return { loading, error, run }
}
