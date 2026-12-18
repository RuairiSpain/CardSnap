import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { analyticsApi } from '@/api/endpoints/analytics'
import { exportsApi, webhooksApi } from '@/api/endpoints/integrations'
import type { Accuracy, AuditEntry, Member, WebhookEndpoint } from '@/api/types'
import AccuracyReport from '@/components/AccuracyReport.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import * as i18n from '@/i18n'
import * as download from '@/lib/download'
import { useAuthStore } from '@/stores/auth'
import { useBillingStore } from '@/stores/billing'
import { useClubStore } from '@/stores/club'
import { useTeamStore } from '@/stores/team'
import { useUiStore } from '@/stores/ui'
import AccuracyView from '@/views/AccuracyView.vue'
import AuditLogView from '@/views/AuditLogView.vue'
import BillingView from '@/views/BillingView.vue'
import IntegrationsView from '@/views/IntegrationsView.vue'
import SettingsView from '@/views/SettingsView.vue'
import TeamView from '@/views/TeamView.vue'
import { makeBilling, makeClub, makePlan, makeTrialPlan, makeUsage } from '../../fixtures'
import { flushPromises, mountView, setupApp } from '../../helpers'

function member(overrides: Partial<Member> = {}): Member {
  return { id: 'm1', user_id: 'user-1', email: 'ana', display_name: 'Ana', role: 'owner', created_at: '2026-01-01T00:00:00Z', ...overrides }
}

describe('TeamView', () => {
  async function mountTeam(role: 'owner' | 'admin' | 'staff' = 'owner') {
    const ctx = await setupApp('/c/club-1/team', { role })
    const team = useTeamStore()
    vi.spyOn(team, 'load').mockImplementation(async () => {
      team.members = [
        member({ role }),
        member({ id: 'm2', user_id: 'u2', display_name: 'Bo', role: 'owner' }),
        member({ id: 'm3', user_id: 'u3', display_name: 'Cy', role: 'staff' })
      ]
      team.invites = [{ id: 'i1', email: 'dee', role: 'staff', invited_by_user_id: 'user-1', expires_at: '2026-06-01T00:00:00Z', created_at: '2026-05-01T00:00:00Z' }]
    })
    const w = await mountView(TeamView, ctx)
    return { ctx, w, team }
  }

  it('lets owners change roles, invite, copy links and revoke', async () => {
    const { w, team } = await mountTeam()
    expect(w.findAll('[data-test="member-role"]')).toHaveLength(3)
    const removeButtons = w.findAll('[data-test="remove-member"]')
    expect(removeButtons[0]!.text()).not.toBe(removeButtons[2]!.text())
    const change = vi.spyOn(team, 'changeRole').mockResolvedValue(undefined)
    await w.findAll('[data-test="member-role"]')[2]!.setValue('admin')
    expect(change).toHaveBeenCalledWith('m3', 'admin')

    const invite = vi
      .spyOn(team, 'invite')
      .mockRejectedValueOnce(new Error('x'))
      .mockImplementation(async (email, role) => {
        const created = { invite: { id: 'i2', email, role, invited_by_user_id: 'user-1', expires_at: '', created_at: '' }, accept_url: 'https://app/invite/t' }
        team.lastInvite = created
        return created
      })
    await w.find('[data-test="invite-email"]').setValue('new@example.test')
    await w.find('[data-test="invite-form"]').trigger('submit')
    await flushPromises()
    expect((w.find('[data-test="invite-email"]').element as HTMLInputElement).value).toBe('new@example.test')
    await w.find('[data-test="invite-form"]').trigger('submit')
    await flushPromises()
    expect(invite).toHaveBeenLastCalledWith('new@example.test', 'staff')
    expect((w.find('[data-test="invite-email"]').element as HTMLInputElement).value).toBe('')
    expect(w.find('[data-test="invite-link"]').text()).toContain('https://app/invite/t')

    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('denied'))
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    await w.find('[data-test="copy-link"]').trigger('click')
    await flushPromises()
    expect(useUiStore().toasts.at(-1)?.key).toBe('team.copied')
    await w.find('[data-test="copy-link"]').trigger('click')
    await flushPromises()
    expect(useUiStore().toasts.at(-1)?.key).toBe('team.copyFailed')

    const revoke = vi.spyOn(team, 'revoke').mockResolvedValue(undefined)
    await w.find('[data-test="revoke"]').trigger('click')
    expect(revoke).toHaveBeenCalledWith('i1')
  })

  it('removes members after confirmation', async () => {
    const { w, team } = await mountTeam()
    const remove = vi.spyOn(team, 'removeMember').mockResolvedValue(undefined)
    const dialog = w.findComponent(ConfirmDialog)
    await w.findAll('[data-test="remove-member"]')[2]!.trigger('click')
    expect(dialog.props('message')).toContain('Cy')
    dialog.vm.$emit('cancel')
    await nextTick()
    expect(dialog.props('open')).toBe(false)
    await w.findAll('[data-test="remove-member"]')[2]!.trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(remove).toHaveBeenCalledWith('m3')
  })

  it('limits admins and staff', async () => {
    const admin = await mountTeam('admin')
    expect(admin.w.findAll('[data-test="member-role"]')).toHaveLength(2)
    expect(admin.w.findAll('[data-test="remove-member"]')).toHaveLength(2)
    expect(admin.w.find('[data-test="member-role"] option[disabled]').exists()).toBe(false)
    const staff = await mountTeam('staff')
    expect(staff.w.findAll('[data-test="member-role"]')).toHaveLength(0)
    expect(staff.w.findAll('[data-test="remove-member"]')).toHaveLength(2)

    const ctx = await setupApp('/c/club-1/team')
    useAuthStore().me = null
    const team = useTeamStore()
    vi.spyOn(team, 'load').mockImplementation(async () => {
      team.members = [member({ role: 'staff' })]
      throw new Error('partial')
    })
    const w = await mountView(TeamView, ctx)
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w.find('[data-test="remove-member"]').exists()).toBe(true)
  })
})

describe('BillingView', () => {
  async function mountBilling(info = makeBilling(), options: { query?: string; role?: 'owner' | 'admin' } = {}) {
    const ctx = await setupApp(`/c/club-1/billing${options.query ?? ''}`, { role: options.role ?? 'owner' })
    const billing = useBillingStore()
    vi.spyOn(billing, 'load').mockImplementation(async () => {
      billing.billing = info
      billing.plans = [
        makeTrialPlan(),
        makePlan({
          code: 'starter',
          included_cards: 500,
          max_members: 5,
          max_courses: 1,
          overage_allowed: false,
          webhooks_enabled: false,
          prices: { GBP: { month: 1900, year: 19000, overage_per_card: 0 } }
        }),
        makePlan(),
        makePlan({ code: 'premier', max_members: null, max_courses: null, prices: { EUR: { month: 9900, year: 99000, overage_per_card: 4 } } })
      ]
      billing.usageHistory = [
        { period: '2026-04', used_cards: 1800, included_cards: 2000, overage_cards: 0, overage_invoiced: false },
        { period: '2026-03', used_cards: 2100, included_cards: 2000, overage_cards: 100, overage_invoiced: true }
      ]
    })
    const w = await mountView(BillingView, ctx)
    return { ctx, w, billing }
  }

  it('shows a paid subscription with portal access', async () => {
    const { w, billing } = await mountBilling(makeBilling({ cancel_at_period_end: true, subscription_status: 'past_due' }), { query: '?checkout=success' })
    expect(w.find('[data-test="checkout-success"]').exists()).toBe(true)
    expect(w.find('[data-test="past-due"]').exists()).toBe(true)
    expect(w.findAll('[data-test="plan"]')).toHaveLength(3)
    expect(w.find('[data-test="plan"].is-current').exists()).toBe(true)
    expect((w.find('[data-test="currency"]').element as HTMLSelectElement).disabled).toBe(true)
    expect(w.findAll('[data-test="usage-history"] tbody tr')).toHaveLength(2)
    const prices = () => w.findAll('[data-test="plan"] .plan-card__price').map((p) => p.text())
    expect(prices()).toContain('–')
    const portal = vi.spyOn(billing, 'openPortal').mockResolvedValue(undefined)
    await w.find('[data-test="portal"]').trigger('click')
    await w.findAll('[data-test="plan"] .btn:not(.btn--primary)')[0]!.trigger('click')
    expect(portal).toHaveBeenCalledTimes(2)
    const monthly = prices()
    await w.find('[data-test="interval-year"]').setValue(true)
    expect(prices()).not.toEqual(monthly)
  })

  it('offers checkout during the trial using plan values from /meta/plans', async () => {
    const trialInfo = makeBilling({
      plan_code: 'trial',
      currency: null,
      interval: null,
      current_period_end: null,
      trial_ends_at: '2026-06-01T00:00:00Z',
      subscription_status: 'trialing',
      plan: makeTrialPlan(),
      usage: makeUsage({ included_cards: 10, used_cards: 4 })
    })
    const { w, billing } = await mountBilling(trialInfo, { query: '?checkout=cancel' })
    expect(w.find('[data-test="checkout-cancel"]').exists()).toBe(true)
    expect(w.find('[data-test="trial-offer"]').text()).toContain('10')
    expect(w.find('[data-test="portal"]').exists()).toBe(false)
    expect((w.find('[data-test="currency"]').element as HTMLSelectElement).disabled).toBe(true)
    useClubStore().club = makeClub({ settings: { ...makeClub().settings, currency: null } })
    await nextTick()
    const select = w.find('[data-test="currency"]').element as HTMLSelectElement
    expect(select.disabled).toBe(false)
    expect(select.value).toBe('EUR')
    const checkout = vi.spyOn(billing, 'checkout').mockResolvedValue(undefined)
    await w.find('[data-test="currency"]').setValue('GBP')
    await w.find('[data-test="interval-year"]').setValue(true)
    await w.find('[data-test="choose-pro"]').trigger('click')
    expect(checkout).toHaveBeenCalledWith('pro', 'year', 'GBP')
  })

  it('falls back to the club country and is read-only without manage rights', async () => {
    const ctx = await setupApp('/c/club-1/billing', { role: 'admin' })
    useClubStore().club = makeClub({ country: 'GB', settings: { ...makeClub().settings, currency: null } })
    const billing = useBillingStore()
    vi.spyOn(billing, 'load').mockImplementation(async () => {
      billing.billing = makeBilling({ plan_code: 'trial', currency: null, can_manage: false })
      billing.plans = [makePlan()]
    })
    const w = await mountView(BillingView, ctx)
    expect((w.find('[data-test="currency"]').element as HTMLSelectElement).value).toBe('GBP')
    expect(w.find('[data-test="read-only"]').exists()).toBe(true)
    expect(w.find('[data-test="choose-pro"]').exists()).toBe(false)
    expect(w.find('[data-test="trial-offer"]').text()).toContain('10')

    const ctx2 = await setupApp('/c/club-1/billing')
    useClubStore().club = null
    vi.spyOn(useBillingStore(), 'load').mockRejectedValueOnce(new Error('x'))
    const w2 = await mountView(BillingView, ctx2)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w2.find('[data-test="current-plan"]').exists()).toBe(false)
  })
})

describe('SettingsView', () => {
  it('saves the profile and switches locale', async () => {
    const ctx = await setupApp('/c/club-1/settings')
    const auth = useAuthStore()
    const update = vi.spyOn(auth, 'updateProfile').mockResolvedValue(undefined)
    const setLocale = vi.spyOn(i18n, 'setLocale')
    const w = await mountView(SettingsView, ctx)
    expect((w.find('[data-test="display-name"]').element as HTMLInputElement).value).toBe('Ana López')
    await w.find('[data-test="display-name"]').setValue(' Ana ')
    await w.find('[data-test="user-locale"]').setValue('fr')
    await w.find('[data-test="profile-form"]').trigger('submit')
    await flushPromises()
    expect(setLocale).toHaveBeenCalledWith('fr')
    expect(update).toHaveBeenCalledWith({ display_name: 'Ana', locale: 'fr' })
    i18n.setLocale('en')
  })

  it('saves club settings for admins', async () => {
    const ctx = await setupApp('/c/club-1/settings')
    const club = useClubStore()
    club.club = makeClub({ settings: { ...makeClub().settings, monthly_card_cap: 300 } })
    const updateClub = vi.spyOn(club, 'updateClub').mockResolvedValue(makeClub())
    const w = await mountView(SettingsView, ctx)
    expect((w.find('[data-test="monthly-cap"]').element as HTMLInputElement).value).toBe('300')
    const form = w.find('[data-test="club-form"]')
    await form.find('input[type="text"]').setValue(' New name ')
    await form.findAll('input[type="text"]')[1]!.setValue('gb')
    await w.find('[data-test="auto-approve"]').setValue(true)
    await w.find('[data-test="retention"]').setValue('30')
    await form.trigger('submit')
    await flushPromises()
    expect(updateClub.mock.calls[0]?.[0]).toMatchObject({
      name: 'New name',
      country: 'GB',
      settings: { auto_approve_enabled: true, retention_days: 30, monthly_card_cap: 300 }
    })
    await w.find('[data-test="monthly-cap"]').setValue('')
    await form.trigger('submit')
    await flushPromises()
    expect(updateClub.mock.calls[1]?.[0].settings?.monthly_card_cap).toBeNull()
    expect(w.text()).toContain('EUR')
    club.club = null
    await nextTick()
    expect(w.find('[data-test="club-form"]').exists()).toBe(false)
  })

  it('is read-only for staff and handles missing profile/currency', async () => {
    const ctx = await setupApp('/c/club-1/settings', { role: 'staff' })
    useAuthStore().me = null
    useClubStore().club = makeClub({ settings: { ...makeClub().settings, currency: null } })
    const w = await mountView(SettingsView, ctx)
    expect(w.find('[data-test="club-readonly"]').exists()).toBe(true)
    expect((w.find('[data-test="display-name"]').element as HTMLInputElement).value).toBe('')
    expect(w.find('[data-test="club-form"] fieldset').attributes('disabled')).toBeDefined()
    expect(w.text()).not.toContain('EUR')
  })
})

describe('IntegrationsView', () => {
  function endpoint(overrides: Partial<WebhookEndpoint> = {}): WebhookEndpoint {
    return {
      id: 'w1',
      url: 'https://hooks.example.test/a',
      events: ['scan.approved'],
      active: true,
      created_at: '2026-05-01T00:00:00Z',
      last_success_at: null,
      last_failure_at: null,
      failure_count: 0,
      ...overrides
    }
  }

  async function mountIntegrations(webhooks = true) {
    const ctx = await setupApp('/c/club-1/integrations')
    vi.spyOn(useBillingStore(), 'loadPlans').mockResolvedValue([makePlan({ webhooks_enabled: webhooks })])
    vi.spyOn(webhooksApi, 'list').mockResolvedValue([endpoint()])
    const w = await mountView(IntegrationsView, ctx)
    return { ctx, w }
  }

  it('creates webhooks and shows the secret once', async () => {
    const { w } = await mountIntegrations()
    expect(w.findAll('[data-test="webhook"]')).toHaveLength(1)
    const create = vi
      .spyOn(webhooksApi, 'create')
      .mockRejectedValueOnce(new Error('x'))
      .mockResolvedValue({ endpoint: endpoint({ id: 'w2', active: false }), secret: 'whsec_1' })
    const boxes = w.findAll('[data-test="webhook-form"] input[type="checkbox"]')
    await boxes[0]!.setValue(false)
    expect(w.find('[data-test="webhook-submit"]').attributes('disabled')).toBeDefined()
    await boxes[1]!.setValue(true)
    await boxes[2]!.setValue(true)
    await w.find('[data-test="webhook-url"]').setValue('https://hooks.example.test/b ')
    await w.find('[data-test="webhook-form"]').trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="secret"]').exists()).toBe(false)
    await w.find('[data-test="webhook-form"]').trigger('submit')
    await flushPromises()
    expect(create).toHaveBeenLastCalledWith('https://hooks.example.test/b', ['scan.rejected', 'competition.published'])
    expect(w.find('[data-test="secret"] code').text()).toBe('whsec_1')
    expect(w.findAll('[data-test="webhook"]')).toHaveLength(2)
    await w.find('[data-test="secret"] button').trigger('click')
    expect(w.find('[data-test="secret"]').exists()).toBe(false)
  })

  it('toggles, tests, rotates, lists deliveries and deletes endpoints', async () => {
    const { w } = await mountIntegrations()
    const update = vi.spyOn(webhooksApi, 'update').mockRejectedValueOnce(new Error('x')).mockResolvedValue(endpoint({ active: false, failure_count: 2 }))
    const label = w.find('[data-test="toggle-active"]').text()
    await w.find('[data-test="toggle-active"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="toggle-active"]').text()).toBe(label)
    await w.find('[data-test="toggle-active"]').trigger('click')
    await flushPromises()
    expect(update).toHaveBeenLastCalledWith('w1', { active: false })
    expect(w.find('[data-test="toggle-active"]').text()).not.toBe(label)

    const test = vi.spyOn(webhooksApi, 'test').mockResolvedValue({ delivery_id: 'd' })
    await w.find('[data-test="test"]').trigger('click')
    await flushPromises()
    expect(test).toHaveBeenCalledWith('w1')
    expect(useUiStore().toasts.at(-1)?.key).toBe('integrations.testSent')

    vi.spyOn(webhooksApi, 'rotateSecret').mockRejectedValueOnce(new Error('x')).mockResolvedValue({ secret: 'whsec_2' })
    await w.find('[data-test="rotate"]').trigger('click')
    await flushPromises()
    await w.find('[data-test="rotate"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="secret"] code').text()).toBe('whsec_2')

    vi.spyOn(webhooksApi, 'deliveries')
      .mockRejectedValueOnce(new Error('x'))
      .mockResolvedValue({
        items: [
          { id: 'd1', event_type: 'scan.approved', status: 'delivered', attempts: 1, last_status_code: 200, created_at: '2026-05-01T00:00:00Z', next_attempt_at: null },
          { id: 'd2', event_type: 'scan.rejected', status: 'failed', attempts: 3, last_status_code: null, created_at: '2026-05-01T00:00:00Z', next_attempt_at: null }
        ],
        next_cursor: null
      })
    await w.find('[data-test="deliveries"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-test="delivery-table"]').exists()).toBe(false)
    await w.find('[data-test="deliveries"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-test="delivery-table"] tbody tr')).toHaveLength(2)

    const remove = vi.spyOn(webhooksApi, 'remove').mockRejectedValueOnce(new Error('x')).mockResolvedValue(undefined)
    const dialog = w.findComponent(ConfirmDialog)
    await w.find('[data-test="delete"]').trigger('click')
    dialog.vm.$emit('cancel')
    await nextTick()
    expect(dialog.props('open')).toBe(false)
    await w.find('[data-test="delete"]').trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(w.findAll('[data-test="webhook"]')).toHaveLength(1)
    await w.find('[data-test="delete"]').trigger('click')
    dialog.vm.$emit('confirm')
    await flushPromises()
    expect(remove).toHaveBeenCalledTimes(2)
    expect(w.findAll('[data-test="webhook"]')).toHaveLength(0)
  })

  it('shows the upgrade hint when webhooks are not in the plan and exports rounds', async () => {
    const { w } = await mountIntegrations(false)
    expect(w.find('[data-test="webhooks-upgrade"]').exists()).toBe(true)
    expect(w.find('[data-test="webhook-form"]').exists()).toBe(false)
    const blob = new Blob(['csv'])
    const csv = vi.spyOn(exportsApi, 'roundsCsv').mockResolvedValue(blob)
    const dl = vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    await w.find('[data-test="export-form"]').trigger('submit')
    await flushPromises()
    expect(csv).toHaveBeenLastCalledWith({ from: undefined, to: undefined })
    expect(dl).toHaveBeenLastCalledWith(blob, 'rounds-all-all.csv')
    const dates = w.findAll('[data-test="export-form"] input')
    await dates[0]!.setValue('2026-01-01')
    await dates[1]!.setValue('2026-03-31')
    await w.find('[data-test="export-form"]').trigger('submit')
    await flushPromises()
    expect(dl).toHaveBeenLastCalledWith(blob, 'rounds-2026-01-01-2026-03-31.csv')
    csv.mockRejectedValueOnce(new Error('x'))
    await w.find('[data-test="export-form"]').trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
  })

  it('treats a missing club plan as no webhooks and reports load errors', async () => {
    const ctx = await setupApp('/c/club-1/integrations')
    useClubStore().club = null
    vi.spyOn(useBillingStore(), 'loadPlans').mockResolvedValueOnce([makePlan()])
    const w = await mountView(IntegrationsView, ctx)
    expect(w.find('[data-test="webhooks-upgrade"]').exists()).toBe(true)
    const ctx2 = await setupApp('/c/club-1/integrations')
    vi.spyOn(useBillingStore(), 'loadPlans').mockRejectedValueOnce(new Error('x'))
    const w2 = await mountView(IntegrationsView, ctx2)
    expect(w2.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w2.find('[data-test="webhooks-upgrade"]').exists()).toBe(false)
  })
})

describe('AccuracyView', () => {
  const REPORT: Accuracy = {
    scans_reviewed: 10,
    cells_total: 100,
    cells_corrected: 3,
    cell_accuracy: 0.97,
    auto_approved_scans: 2,
    by_band: {},
    by_kind: {},
    by_template: [],
    weekly: []
  }

  it('loads the report with a date range and shows errors', async () => {
    const ctx = await setupApp('/c/club-1/accuracy')
    const accuracy = vi.spyOn(analyticsApi, 'accuracy').mockResolvedValueOnce(REPORT).mockRejectedValueOnce(new Error('x'))
    const w = await mountView(AccuracyView, ctx)
    expect(accuracy).toHaveBeenCalledWith({ from: undefined, to: undefined })
    expect(w.findComponent(AccuracyReport).exists()).toBe(true)
    const dates = w.findAll('input[type="date"]')
    await dates[0]!.setValue('2026-01-01')
    await dates[1]!.setValue('2026-02-01')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(accuracy).toHaveBeenLastCalledWith({ from: '2026-01-01', to: '2026-02-01' })
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    expect(w.findComponent(AccuracyReport).exists()).toBe(true)
  })
})

describe('AuditLogView', () => {
  function entry(overrides: Partial<AuditEntry> = {}): AuditEntry {
    return {
      id: 'a1',
      created_at: '2026-05-01T09:30:00Z',
      user_id: 'user-1',
      user_email: 'ana',
      action: 'scan.approved',
      entity_type: 'scan',
      entity_id: 'scan-1',
      data: { players: 2 },
      ...overrides
    }
  }

  it('filters, pages and renders entries', async () => {
    const ctx = await setupApp('/c/club-1/audit')
    const log = vi
      .spyOn(analyticsApi, 'auditLog')
      .mockResolvedValueOnce({ items: [entry(), entry({ id: 'a2', user_id: null, entity_id: null, data: {} })], next_cursor: 'c2' })
      .mockResolvedValueOnce({ items: [entry({ id: 'a3', user_email: null })], next_cursor: null })
      .mockResolvedValueOnce({ items: [], next_cursor: null })
      .mockRejectedValueOnce(new Error('x'))
      .mockRejectedValueOnce(new Error('x'))
    const w = await mountView(AuditLogView, ctx)
    expect(w.findAll('[data-test="audit-table"] tbody tr')).toHaveLength(2)
    expect(w.findAll('details')).toHaveLength(1)
    await w.find('[data-test="load-more"]').trigger('click')
    await flushPromises()
    expect(log.mock.calls[1]?.[0]).toMatchObject({ cursor: 'c2', limit: 50 })
    expect(w.text()).toContain('user-1')
    expect(w.find('[data-test="load-more"]').exists()).toBe(false)

    const inputs = w.findAll('form input')
    await inputs[0]!.setValue(' scan ')
    await inputs[1]!.setValue(' scan-9 ')
    await inputs[2]!.setValue('2026-01-01')
    await inputs[3]!.setValue('2026-02-01')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(log.mock.calls[2]?.[0]).toEqual({ entity_type: 'scan', entity_id: 'scan-9', from: '2026-01-01', to: '2026-02-01', limit: 50, cursor: undefined })
    expect(w.find('.empty-state').exists()).toBe(true)
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    ;(w.vm as unknown as { cursor: string | null }).cursor = 'c9'
    await nextTick()
    await w.find('[data-test="load-more"]').trigger('click')
    await flushPromises()
    expect(log).toHaveBeenCalledTimes(5)
  })
})
