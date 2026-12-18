import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { ApiError } from '../api/client'
import type { PaymentRequiredDetails } from '../api/types'

export type ToastKind = 'info' | 'success' | 'error'

export interface Toast {
  id: number
  kind: ToastKind
  key: string
  params: Record<string, unknown>
  /** Pre-translated text (e.g. an API error), used instead of `key` when set. */
  text: string | null
  requestId: string | null
}

export interface UpgradePrompt {
  code: string
  details: PaymentRequiredDetails
}

export const TOAST_TIMEOUT_MS = 6000

export const useUiStore = defineStore('ui', () => {
  const toasts = ref<Toast[]>([])
  const upgrade = ref<UpgradePrompt | null>(null)
  const navOpen = ref(false)
  let nextId = 1

  function dismiss(id: number): void {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  function push(toast: Omit<Toast, 'id'>): number {
    const id = nextId++
    toasts.value = [...toasts.value, { ...toast, id }]
    setTimeout(() => dismiss(id), toast.kind === 'error' ? TOAST_TIMEOUT_MS * 2 : TOAST_TIMEOUT_MS)
    return id
  }

  function notify(key: string, kind: ToastKind = 'info', params: Record<string, unknown> = {}): number {
    return push({ kind, key, params, text: null, requestId: null })
  }

  function notifyText(text: string, kind: ToastKind = 'error', requestId: string | null = null): number {
    return push({ kind, key: '', params: {}, text, requestId })
  }

  function showUpgrade(error: ApiError): void {
    upgrade.value = { code: error.code, details: error.details as PaymentRequiredDetails }
  }

  function closeUpgrade(): void {
    upgrade.value = null
  }

  function toggleNav(open?: boolean): void {
    navOpen.value = open ?? !navOpen.value
  }

  return { toasts, upgrade, navOpen, notify, notifyText, dismiss, showUpgrade, closeUpgrade, toggleNav }
})
