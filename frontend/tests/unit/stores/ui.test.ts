import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { TOAST_TIMEOUT_MS, useUiStore } from '@/stores/ui'

beforeEach(() => setActivePinia(createPinia()))

describe('ui store', () => {
  it('adds and auto-dismisses toasts', () => {
    vi.useFakeTimers()
    const ui = useUiStore()
    const id = ui.notify('common.saved', 'success')
    expect(ui.toasts[0]).toMatchObject({ id, key: 'common.saved', kind: 'success', text: null })
    vi.advanceTimersByTime(TOAST_TIMEOUT_MS)
    expect(ui.toasts).toHaveLength(0)
    vi.useRealTimers()
  })

  it('keeps error toasts longer and supports pre-translated text', () => {
    vi.useFakeTimers()
    const ui = useUiStore()
    ui.notifyText('Boom', 'error', 'req-1')
    ui.notify('common.saved')
    expect(ui.toasts[1]?.kind).toBe('info')
    vi.advanceTimersByTime(TOAST_TIMEOUT_MS)
    expect(ui.toasts).toHaveLength(1)
    expect(ui.toasts[0]).toMatchObject({ text: 'Boom', requestId: 'req-1' })
    ui.dismiss(ui.toasts[0]!.id)
    expect(ui.toasts).toHaveLength(0)
    ui.notifyText('Default kind')
    expect(ui.toasts[0]?.kind).toBe('error')
    vi.useRealTimers()
  })

  it('shows and closes the upgrade prompt', () => {
    const ui = useUiStore()
    ui.showUpgrade(new ApiError({ code: 'trial_limit_reached', status: 402, details: { used_cards: 10, included_cards: 10 } }))
    expect(ui.upgrade).toEqual({ code: 'trial_limit_reached', details: { used_cards: 10, included_cards: 10 } })
    ui.closeUpgrade()
    expect(ui.upgrade).toBeNull()
  })

  it('toggles the mobile navigation', () => {
    const ui = useUiStore()
    ui.toggleNav()
    expect(ui.navOpen).toBe(true)
    ui.toggleNav(true)
    expect(ui.navOpen).toBe(true)
    ui.toggleNav()
    expect(ui.navOpen).toBe(false)
  })
})
