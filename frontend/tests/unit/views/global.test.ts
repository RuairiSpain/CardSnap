import { describe, expect, it, vi } from 'vitest'
import { adminApi } from '@/api/endpoints/admin'
import { clubsApi, meApi } from '@/api/endpoints/me'
import { metaApi } from '@/api/endpoints/meta'
import { teamApi } from '@/api/endpoints/team'
import { setAuthProvider } from '@/auth'
import * as download from '@/lib/download'
import { useAuthStore } from '@/stores/auth'
import ClubCreateView from '@/views/ClubCreateView.vue'
import ClubPickerView from '@/views/ClubPickerView.vue'
import InviteAcceptView from '@/views/InviteAcceptView.vue'
import NotFoundView from '@/views/NotFoundView.vue'
import PlatformAdminView from '@/views/PlatformAdminView.vue'
import SignInView from '@/views/SignInView.vue'
import { makeClub, makeMe, makeTrialPlan, makeUsage } from '../../fixtures'
import { fakeAuth, flushPromises, mountView, setupApp } from '../../helpers'

describe('SignInView', () => {
  it('signs in with the dev form and redirects', async () => {
    const ctx = await setupApp('/sign-in?redirect=/c/club-1/scans')
    useAuthStore().authenticated = false
    const provider = fakeAuth()
    setAuthProvider(provider)
    vi.spyOn(metaApi, 'plans').mockRejectedValue(new Error('offline'))
    vi.spyOn(meApi, 'get').mockResolvedValue(makeMe())
    const w = await mountView(SignInView, ctx)
    expect(w.find('[data-test="trial-offer"]').text()).toBe('New clubs start with a free trial: 10 free cards, valid for 1 month.')
    await w.find('[data-test="dev-email"]').setValue('owner.demo')
    await w.find('[data-test="dev-platform"]').setValue(true)
    await w.find('[data-test="dev-form"]').trigger('submit')
    await flushPromises()
    expect(provider.login).toHaveBeenCalledWith({ email: 'owner.demo', platformAdmin: true })
    expect(ctx.router.currentRoute.value.fullPath).toBe('/c/club-1/scans')
  })

  it('uses plan numbers from /meta/plans and the Entra button', async () => {
    const ctx = await setupApp('/sign-in?redirect=//evil.example')
    useAuthStore().authenticated = false
    const provider = fakeAuth({ mode: 'entra' })
    setAuthProvider(provider)
    vi.spyOn(metaApi, 'plans').mockResolvedValue([makeTrialPlan({ included_cards: 12, trial_months: 1 })])
    const w = await mountView(SignInView, ctx)
    expect(w.find('[data-test="trial-offer"]').text()).toContain('12 free cards, valid for 1 month')
    await w.find('[data-test="sign-in"]').trigger('click')
    await flushPromises()
    expect(provider.login).toHaveBeenCalledWith({ redirectPath: '/' })
  })

  it('redirects signed-in users and shows login errors', async () => {
    const ctx = await setupApp('/sign-in')
    await mountView(SignInView, ctx)
    expect(ctx.router.currentRoute.value.fullPath).toBe('/')
    const ctx2 = await setupApp('/sign-in')
    useAuthStore().authenticated = false
    setAuthProvider(fakeAuth({ login: vi.fn(async () => Promise.reject(new Error('email_required'))) }))
    vi.spyOn(metaApi, 'plans').mockResolvedValue([])
    const w = await mountView(SignInView, ctx2)
    await w.find('[data-test="dev-email"]').setValue('x')
    await w.find('[data-test="dev-form"]').trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="error-banner"]').text()).toContain('Enter an email address.')
  })
})

describe('ClubPickerView', () => {
  it('lists memberships with plan status', async () => {
    const ctx = await setupApp('/clubs', { platform: true })
    vi.spyOn(clubsApi, 'list').mockResolvedValue([{ id: 'club-1', name: 'X', role: 'owner', plan_code: 'trial', subscription_status: 'trialing' }])
    const w = await mountView(ClubPickerView, ctx)
    expect(w.find('[data-test="club-link"]').text()).toContain('Real Club X')
    expect(w.text()).toContain('Trial')
    expect(w.text()).toContain('Platform admin')
  })

  it('shows the empty state and errors', async () => {
    const ctx = await setupApp('/clubs')
    useAuthStore().me = makeMe({ memberships: [] })
    vi.spyOn(clubsApi, 'list').mockRejectedValue(new Error('x'))
    const w = await mountView(ClubPickerView, ctx)
    expect(w.find('[data-test="no-clubs"]').exists()).toBe(true)
    expect(w.find('[data-test="error-banner"]').exists()).toBe(true)
    useAuthStore().me = null
    await flushPromises()
    expect(w.find('[data-test="no-clubs"]').exists()).toBe(true)
  })
})

describe('ClubCreateView', () => {
  it('creates a club and opens its dashboard', async () => {
    const ctx = await setupApp('/clubs/new')
    vi.spyOn(metaApi, 'plans').mockResolvedValue([makeTrialPlan()])
    const create = vi.spyOn(clubsApi, 'create').mockResolvedValue(makeClub({ id: 'new-club' }))
    vi.spyOn(meApi, 'get').mockResolvedValue(makeMe())
    const w = await mountView(ClubCreateView, ctx)
    expect(w.find('[data-test="trial-offer"]').text()).toContain('10 free cards, valid for 1 month')
    expect(w.findAll('select')[0]!.text()).toContain('Spain')
    await w.find('[data-test="club-name"]').setValue(' New Club ')
    await w.find('[data-test="club-form"]').trigger('submit')
    await flushPromises()
    expect(create.mock.calls[0]?.[0]).toMatchObject({ name: 'New Club', country: 'ES', units: 'yards', default_locale: 'en' })
    expect(ctx.router.currentRoute.value.params.clubId).toBe('new-club')
  })

  it('falls back to a fixed zone list and stays on errors', async () => {
    const intl = Intl as unknown as { supportedValuesOf?: unknown }
    const original = intl.supportedValuesOf
    intl.supportedValuesOf = undefined
    const ctx = await setupApp('/clubs/new')
    vi.spyOn(metaApi, 'plans').mockRejectedValue(new Error('x'))
    vi.spyOn(clubsApi, 'create').mockRejectedValue(new Error('validation_error'))
    const w = await mountView(ClubCreateView, ctx)
    expect(w.findAll('select')[1]!.findAll('option')).toHaveLength(11)
    await w.find('[data-test="club-name"]').setValue('X')
    await w.find('[data-test="club-form"]').trigger('submit')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('club-create')
    intl.supportedValuesOf = original
  })
})

describe('InviteAcceptView', () => {
  it('accepts an invite when signed in', async () => {
    const ctx = await setupApp('/invite/tok-1')
    vi.spyOn(teamApi, 'lookupInvite').mockResolvedValue({ club_name: 'Real Club X', role: 'staff', expires_at: '2026-05-08T10:00:00Z' })
    vi.spyOn(teamApi, 'acceptInvite').mockResolvedValue({ club_id: 'club-1', role: 'staff' })
    vi.spyOn(meApi, 'get').mockResolvedValue(makeMe())
    const w = await mountView(InviteAcceptView, ctx)
    expect(w.find('[data-test="invite-summary"]').text()).toBe('You have been invited to join Real Club X as Staff.')
    await w.find('[data-test="accept"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.name).toBe('dashboard')
  })

  it('asks signed-out users to sign in and shows invalid invites', async () => {
    const ctx = await setupApp('/invite/tok-2')
    useAuthStore().authenticated = false
    vi.spyOn(teamApi, 'lookupInvite').mockResolvedValue({ club_name: 'X', role: 'admin', expires_at: '2026-05-08T10:00:00Z' })
    const w = await mountView(InviteAcceptView, ctx)
    await w.find('[data-test="sign-in-to-accept"]').trigger('click')
    await flushPromises()
    expect(ctx.router.currentRoute.value.fullPath).toBe('/sign-in?redirect=/invite/tok-2')
    const ctx2 = await setupApp('/invite/bad')
    vi.spyOn(teamApi, 'lookupInvite').mockRejectedValue(new Error('invite_invalid'))
    const w2 = await mountView(InviteAcceptView, ctx2)
    expect(w2.text()).toContain('This invitation is not valid.')
  })

  it('stays put when accepting fails', async () => {
    const ctx = await setupApp('/invite/tok-3')
    vi.spyOn(teamApi, 'lookupInvite').mockResolvedValue({ club_name: 'X', role: 'admin', expires_at: '2026-05-08T10:00:00Z' })
    vi.spyOn(teamApi, 'acceptInvite').mockRejectedValue(new Error('invite_expired'))
    const w = await mountView(InviteAcceptView, ctx)
    await w.find('[data-test="accept"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('This invitation has expired.')
    expect(ctx.router.currentRoute.value.name).toBe('invite')
  })
})

describe('NotFoundView', () => {
  it('links home', async () => {
    const ctx = await setupApp('/nope')
    const w = await mountView(NotFoundView, ctx)
    expect(w.text()).toContain('Page not found')
  })
})

describe('PlatformAdminView', () => {
  const club = {
    id: 'c9',
    name: 'Trial Club',
    country: 'GB',
    plan_code: 'trial' as const,
    subscription_status: 'trialing' as const,
    created_at: '2026-01-01T00:00:00Z',
    usage: makeUsage({ used_cards: 3, included_cards: 10 }),
    members_count: 2
  }

  it('lists clubs, pages, extends trials and grants cards', async () => {
    const ctx = await setupApp('/admin', { platform: true })
    const clubs = vi
      .spyOn(adminApi, 'clubs')
      .mockResolvedValueOnce({ items: [club], next_cursor: 'n' })
      .mockResolvedValueOnce({ items: [{ ...club, id: 'c10', plan_code: 'pro' }], next_cursor: null })
      .mockResolvedValue({ items: [club], next_cursor: null })
    const extend = vi.spyOn(adminApi, 'extendTrial').mockResolvedValue(makeClub())
    const grant = vi.spyOn(adminApi, 'grantCards').mockResolvedValue(makeUsage())
    const w = await mountView(PlatformAdminView, ctx)
    expect(w.text()).toContain('3 of 10 cards used')
    await w.find('[data-test="load-more"]').trigger('click')
    await flushPromises()
    expect(clubs.mock.calls[1]?.[0]).toMatchObject({ cursor: 'n' })
    await w.find('[data-test="extend"]').trigger('click')
    await w.find('[data-test="days"]').setValue(30)
    await w.find('[data-test="confirm-ok"]').trigger('click')
    await flushPromises()
    expect(extend).toHaveBeenCalledWith('c9', 30)
    await w.findAll('[data-test="grant"]')[0]!.trigger('click')
    await w.find('[data-test="cards"]').setValue(100)
    await w.find('[data-test="reason"]').setValue(' goodwill ')
    await w.find('[data-test="confirm-ok"]').trigger('click')
    await flushPromises()
    expect(grant).toHaveBeenCalledWith('c9', 100, 'goodwill')
    await w.find('[data-test="admin-q"]').setValue('trial')
    await w.find('form').trigger('submit')
    await w.find('[data-test="grant"]').trigger('click')
    await w.find('[data-test="confirm-cancel"]').trigger('click')
  })

  it('shows accuracy across clubs and downloads the dataset', async () => {
    const ctx = await setupApp('/admin', { platform: true })
    vi.spyOn(adminApi, 'clubs').mockResolvedValue({ items: [], next_cursor: null })
    vi.spyOn(adminApi, 'accuracy').mockResolvedValue({
      scans_reviewed: 1,
      cells_total: 10,
      cells_corrected: 1,
      cell_accuracy: 0.9,
      auto_approved_scans: 0,
      by_band: {},
      by_kind: {},
      by_template: [],
      weekly: [],
      by_club: [{ club_id: 'c9', total: 10, corrected: 1 }, { club_id: 'c10', club_name: 'Named', total: 5, corrected: 0 }]
    })
    vi.spyOn(adminApi, 'evaluationDataset').mockResolvedValue(new Blob(['{}']))
    const save = vi.spyOn(download, 'downloadBlob').mockImplementation(() => undefined)
    const w = await mountView(PlatformAdminView, ctx)
    await w.find('[data-test="admin-accuracy"]').trigger('click')
    await w.findAll('form')[1]!.trigger('submit')
    await flushPromises()
    expect(w.text()).toContain('Named')
    expect(w.text()).toContain('c9')
    await w.find('[data-test="dataset"]').trigger('click')
    await flushPromises()
    expect(save).toHaveBeenCalledWith(expect.any(Blob), 'evaluation-dataset.jsonl')
  })

  it('reports failures without changing state', async () => {
    const ctx = await setupApp('/admin', { platform: true })
    vi.spyOn(adminApi, 'clubs').mockResolvedValueOnce({ items: [club], next_cursor: 'n' }).mockRejectedValue(new Error('x'))
    vi.spyOn(adminApi, 'extendTrial').mockRejectedValue(new Error('not_on_trial'))
    vi.spyOn(adminApi, 'accuracy').mockRejectedValue(new Error('x'))
    const w = await mountView(PlatformAdminView, ctx)
    await w.find('[data-test="load-more"]').trigger('click')
    await flushPromises()
    expect(w.findAll('tbody tr')).toHaveLength(1)
    await w.find('[data-test="extend"]').trigger('click')
    await w.find('[data-test="confirm-ok"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('This club is not on a trial.')
    await w.findAll('form')[1]!.trigger('submit')
    await flushPromises()
    expect(w.find('[data-test="accuracy-report"]').exists()).toBe(false)
    await w.find('form').trigger('submit')
    await flushPromises()
  })
})
