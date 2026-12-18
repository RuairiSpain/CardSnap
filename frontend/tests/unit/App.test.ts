import { describe, expect, it, vi } from 'vitest'
import App from '@/App.vue'
import { useAuthStore } from '@/stores/auth'
import { useOfflineQueueStore } from '@/stores/offlineQueue'
import { flushPromises, mountView, setupApp } from '../helpers'

const ShellStub = { name: 'AppShell', template: '<div class="shell-stub"><slot /></div>' }

async function mountApp(path: string, authenticated = true) {
  const ctx = await setupApp(path)
  useAuthStore().authenticated = authenticated
  const queue = useOfflineQueueStore()
  const load = vi.spyOn(queue, 'load').mockResolvedValue(undefined)
  const flush = vi.spyOn(queue, 'flush').mockResolvedValue({ uploaded: 0, failed: 0 })
  const w = await mountView(App, ctx, { global: { stubs: { AppShell: ShellStub } } })
  return { w, load, flush }
}

describe('App', () => {
  it('loads and flushes the offline queue at start and when back online', async () => {
    const { w, load, flush } = await mountApp('/c/club-1/dashboard')
    expect(w.find('.shell-stub').exists()).toBe(true)
    expect(load).toHaveBeenCalled()
    expect(flush).toHaveBeenCalledTimes(1)
    flush.mockRejectedValueOnce(new Error('offline again'))
    window.dispatchEvent(new Event('online'))
    await flushPromises()
    expect(flush).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('switches visible queues and flush targets with the authenticated owner', async () => {
    const ctx = await setupApp()
    const auth = useAuthStore()
    const queue = useOfflineQueueStore()
    const load = vi.spyOn(queue, 'load').mockResolvedValue(undefined)
    const flush = vi.spyOn(queue, 'flush').mockResolvedValue({ uploaded: 0, failed: 0 })
    const w = await mountView(App, ctx, { global: { stubs: { AppShell: ShellStub } } })
    auth.me = { ...auth.me!, id: 'other-owner' }
    await flushPromises()
    expect(load).toHaveBeenCalledTimes(2)
    expect(flush).toHaveBeenCalledTimes(2)
    auth.authenticated = false
    auth.me = null
    await flushPromises()
    expect(load).toHaveBeenCalledTimes(3)
    expect(flush).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('still flushes when IndexedDB is unavailable, and skips flushing when signed out', async () => {
    const ctx = await setupApp('/c/club-1/dashboard')
    const queue = useOfflineQueueStore()
    vi.spyOn(queue, 'load').mockRejectedValue(new Error('idb'))
    const flush = vi.spyOn(queue, 'flush').mockResolvedValue({ uploaded: 0, failed: 0 })
    const w = await mountView(App, ctx, { global: { stubs: { AppShell: ShellStub } } })
    expect(flush).toHaveBeenCalledTimes(1)
    w.unmount()

    const signedOut = await mountApp('/c/club-1/dashboard', false)
    expect(signedOut.flush).not.toHaveBeenCalled()
    signedOut.w.unmount()
  })

  it('renders bare routes without the shell', async () => {
    const { w } = await mountApp('/sign-in', false)
    expect(w.find('.shell-stub').exists()).toBe(false)
    w.unmount()
  })
})
