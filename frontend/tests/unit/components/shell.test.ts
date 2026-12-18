import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { meApi } from '@/api/endpoints/me'
import AppShell from '@/components/AppShell.vue'
import BandIcon from '@/components/BandIcon.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import NavBar from '@/components/NavBar.vue'
import StatusChip from '@/components/StatusChip.vue'
import ToastHost from '@/components/ToastHost.vue'
import UpgradePrompt from '@/components/UpgradePrompt.vue'
import UsageMeter from '@/components/UsageMeter.vue'
import { currentLocale } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { useClubStore } from '@/stores/club'
import { useOfflineQueueStore } from '@/stores/offlineQueue'
import { useUiStore } from '@/stores/ui'
import { makeMe, makeUsage } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

describe('AppShell', () => {
  it('renders the skip link, navigation and slot', async () => {
    const ctx = await setupApp()
    const wrapper = await mountView(AppShell, ctx, { slots: { default: '<p id="content">Hi</p>' } })
    expect(wrapper.find('.skip-link').text()).toBe('Skip to main content')
    expect(wrapper.find('#main #content').exists()).toBe(true)
  })
})

describe('NavBar', () => {
  it('shows role-filtered links for the current club', async () => {
    const staff = await setupApp('/c/club-1/dashboard', { role: 'staff' })
    const w1 = await mountView(NavBar, staff)
    expect(w1.text()).toContain('Capture')
    expect(w1.text()).not.toContain('Audit log')
    expect(w1.find('[data-test="club-name"]').text()).toBe('Real Club X')
    expect(w1.find('[data-test="platform-link"]').exists()).toBe(false)
    const admin = await setupApp('/c/club-1/dashboard', { role: 'admin', platform: true })
    const w2 = await mountView(NavBar, admin)
    expect(w2.text()).toContain('Audit log')
    expect(w2.find('[data-test="platform-link"]').exists()).toBe(true)
  })

  it('hides club links without a club and shows the queue badge', async () => {
    const ctx = await setupApp('/clubs')
    useClubStore().currentClubId = null
    useClubStore().club = null
    const w = await mountView(NavBar, ctx)
    expect(w.findAll('.navbar__links')[0]?.findAll('li')).toHaveLength(0)
    expect(w.find('[data-test="queue-badge"]').exists()).toBe(false)
    useClubStore().currentClubId = 'club-1'
    useOfflineQueueStore().items = [{ status: 'pending' } as never, { status: 'failed' } as never]
    await flushPromises()
    expect(w.find('[data-test="queue-badge"]').text()).toBe('2 captures waiting')
  })

  it('toggles the menu, tracks online state and signs out', async () => {
    const ctx = await setupApp()
    const w = await mountView(NavBar, ctx)
    await w.find('.navbar__toggle').trigger('click')
    expect(w.find('.navbar__toggle').attributes('aria-expanded')).toBe('true')
    await w.find('.navbar__link').trigger('click')
    expect(useUiStore().navOpen).toBe(false)
    window.dispatchEvent(new Event('offline'))
    await flushPromises()
    expect(w.find('[data-test="online-status"]').text()).toBe('Offline')
    window.dispatchEvent(new Event('online'))
    useAuthStore().me = makeMe({ display_name: '' })
    await flushPromises()
    expect(w.find('.navbar__user').text()).toBe('ana.lopez.example')
    await w.find('[data-test="sign-out"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('sign-in')
    expect(useClubStore().club).toBeNull()
  })
})

describe('LanguageSwitcher', () => {
  it('switches the locale and syncs the profile', async () => {
    const ctx = await setupApp()
    const update = vi.spyOn(meApi, 'update').mockResolvedValue(makeMe({ locale: 'es' }))
    const w = await mountView(LanguageSwitcher, ctx)
    await w.find('select').setValue('es')
    await flushPromises()
    expect(currentLocale()).toBe('es')
    expect(update).toHaveBeenCalledWith({ locale: 'es' })
  })

  it('ignores unknown values, tolerates sync failures and skips sync when signed out', async () => {
    const ctx = await setupApp()
    const update = vi.spyOn(meApi, 'update').mockRejectedValue(new Error('x'))
    const w = await mountView(LanguageSwitcher, ctx)
    const select = w.find('select').element as HTMLSelectElement
    const bogus = document.createElement('option')
    bogus.value = 'xx'
    select.appendChild(bogus)
    await w.find('select').setValue('xx')
    expect(update).not.toHaveBeenCalled()
    await w.find('select').setValue('fr')
    await flushPromises()
    expect(currentLocale()).toBe('fr')
    useAuthStore().authenticated = false
    await w.find('select').setValue('de')
    expect(update).toHaveBeenCalledTimes(1)
  })
})

describe('ToastHost', () => {
  it('renders keyed and text toasts with request ids and dismisses them', async () => {
    const ctx = await setupApp()
    const w = await mountView(ToastHost, ctx)
    const ui = useUiStore()
    ui.notify('common.saved', 'success')
    ui.notifyText('Server said no', 'error', 'req-1')
    await flushPromises()
    const toasts = w.findAll('[data-test="toast"]')
    expect(toasts[0]?.text()).toContain('Saved')
    expect(toasts[0]?.attributes('role')).toBe('status')
    expect(toasts[1]?.attributes('role')).toBe('alert')
    expect(toasts[1]?.text()).toContain('Reference: req-1')
    await toasts[0]!.find('button').trigger('click')
    expect(ui.toasts).toHaveLength(1)
  })
})

describe('UpgradePrompt', () => {
  it('explains the 402 and links owners to billing', async () => {
    const ctx = await setupApp()
    const w = await mountView(UpgradePrompt, ctx)
    expect(w.find('[data-test="upgrade-prompt"]').exists()).toBe(false)
    useUiStore().showUpgrade(new ApiError({ code: 'trial_limit_reached', status: 402, details: { used_cards: 10, included_cards: 10 } }))
    await flushPromises()
    expect(w.text()).toContain('free trial card allowance')
    expect(w.text()).toContain('10 of 10 cards used.')
    await w.find('[data-test="view-plans"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('billing')
    expect(useUiStore().upgrade).toBeNull()
  })

  it('asks non-owners to contact an owner and falls back for unknown codes', async () => {
    const ctx = await setupApp('/c/club-1/dashboard', { role: 'staff' })
    const w = await mountView(UpgradePrompt, ctx)
    useUiStore().showUpgrade(new ApiError({ code: 'brand_new_code', status: 402 }))
    await flushPromises()
    expect(w.text()).toContain('Ask a club owner')
    expect(w.text()).toContain('Your subscription is not active')
    expect(w.find('[data-test="view-plans"]').exists()).toBe(false)
    await w.find('button').trigger('click')
    expect(useUiStore().upgrade).toBeNull()
  })
})

describe('ErrorBanner', () => {
  it('renders nothing without an error', () => {
    expect(mount(ErrorBanner, { props: { error: null } }).find('[data-test="error-banner"]').exists()).toBe(false)
  })

  it('shows translated API errors with field details and request id', () => {
    const error = new ApiError({
      code: 'validation_error',
      status: 422,
      requestId: 'req-2',
      details: { errors: [{ loc: ['body', 'name'], type: 'missing' }, { path: 'grids[0]', code: 'duplicate_hole' }, {}] }
    })
    const w = mount(ErrorBanner, { props: { error } })
    expect(w.text()).toContain('Some fields are not valid.')
    expect(w.findAll('li').map((li) => li.text())).toEqual(['name missing', 'grids[0] duplicate_hole', ''])
    expect(w.text()).toContain('Reference: req-2')
  })

  it('handles plain errors and errors without a details list', () => {
    expect(mount(ErrorBanner, { props: { error: new Error('x') } }).text()).toContain('Something went wrong')
    const w = mount(ErrorBanner, { props: { error: new ApiError({ code: 'conflict', status: 409, details: { errors: 'nope' } }) } })
    expect(w.findAll('li')).toHaveLength(0)
  })
})

describe('ConfirmDialog', () => {
  it('focuses the dialog, confirms and cancels (including Escape)', async () => {
    const w = mount(ConfirmDialog, { props: { open: false, title: 'Delete?', message: 'Sure?' }, attachTo: document.body })
    expect(w.find('[data-test="confirm-dialog"]').exists()).toBe(false)
    await w.setProps({ open: true })
    await flushPromises()
    expect(document.activeElement?.getAttribute('data-test')).toBe('confirm-cancel')
    expect(w.text()).toContain('Sure?')
    expect(w.find('[data-test="confirm-ok"]').text()).toBe('Confirm')
    await w.find('[data-test="confirm-ok"]').trigger('click')
    await w.find('[data-test="confirm-cancel"]').trigger('click')
    await w.find('.modal-backdrop').trigger('keydown', { key: 'Escape' })
    await w.find('.modal-backdrop').trigger('keydown', { key: 'Enter' })
    expect(w.emitted('confirm')).toHaveLength(1)
    expect(w.emitted('cancel')).toHaveLength(2)
    await w.setProps({ open: false })
  })

  it('requires typing the confirmation text and respects busy', async () => {
    const w = mount(ConfirmDialog, { props: { open: true, title: 'Erase', requireText: 'ERASE', confirmLabel: 'Erase it', danger: true } })
    const ok = w.find('[data-test="confirm-ok"]')
    expect(ok.text()).toBe('Erase it')
    expect(ok.classes()).toContain('btn--danger')
    expect(ok.attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('Type ERASE to confirm')
    await w.find('[data-test="confirm-text"]').setValue('ERASE')
    expect(w.find('[data-test="confirm-ok"]').attributes('disabled')).toBeUndefined()
    await w.setProps({ busy: true })
    expect(w.find('[data-test="confirm-ok"]').attributes('disabled')).toBeDefined()
  })
})

describe('small widgets', () => {
  it('StatusChip and BandIcon translate their labels', () => {
    expect(mount(StatusChip, { props: { status: 'needs_review' } }).text()).toBe('Needs review')
    const icon = mount(BandIcon, { props: { band: 'red' } })
    expect(icon.text()).toBe('✕')
    expect(icon.attributes('aria-label')).toBe('Low confidence')
  })

  it('UsageMeter shows usage, overage and caps', async () => {
    const ctx = await setupApp()
    const w = await mountView(UsageMeter, ctx, { props: { usage: makeUsage() } })
    expect(w.text()).toContain('1,210 of 2,000 cards used')
    expect(w.text()).toContain('790 cards remaining')
    expect(w.text()).toContain('Monthly limit: 6,000 cards')
    expect(w.find('[role="progressbar"]').attributes('aria-valuenow')).toBe('61')
    await w.setProps({ usage: makeUsage({ period: 'trial', used_cards: 2100, overage_cards: 100, cap_cards: null }) })
    expect(w.text()).toContain('trial total')
    expect(w.find('[data-test="overage"]').text().replace(/\s+/g, ' ')).toContain('100 extra cards · €0.05 per extra card')
    expect(w.classes()).toContain('usage-meter--over')
    await w.setProps({ usage: makeUsage({ overage_cards: 1, overage_unit_amount: null }) })
    expect(w.find('[data-test="overage"]').text()).toBe('1 extra card')
  })
})
