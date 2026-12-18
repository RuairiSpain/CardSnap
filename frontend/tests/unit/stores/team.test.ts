import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { teamApi } from '@/api/endpoints/team'
import type { Invite, Member } from '@/api/types'
import { useTeamStore } from '@/stores/team'

beforeEach(() => setActivePinia(createPinia()))

const member = (id: string, role: Member['role'] = 'staff'): Member => ({
  id,
  user_id: `u-${id}`,
  email: `${id}.example`,
  display_name: id,
  role,
  created_at: '2026-01-01T00:00:00Z'
})
const invite = (id: string): Invite => ({
  id,
  email: `${id}.example`,
  role: 'staff',
  invited_by_user_id: 'u',
  expires_at: '2026-01-08T00:00:00Z',
  created_at: '2026-01-01T00:00:00Z'
})

describe('team store', () => {
  it('loads members and invites, changes roles and removes members', async () => {
    vi.spyOn(teamApi, 'members').mockResolvedValue([member('a'), member('b')])
    vi.spyOn(teamApi, 'invites').mockResolvedValue([invite('i1')])
    const team = useTeamStore()
    await team.load()
    expect(team.members).toHaveLength(2)
    vi.spyOn(teamApi, 'updateMember').mockResolvedValue(member('a', 'admin'))
    await team.changeRole('a', 'admin')
    expect(team.members.map((m) => m.role)).toEqual(['admin', 'staff'])
    vi.spyOn(teamApi, 'removeMember').mockResolvedValue(undefined)
    await team.removeMember('b')
    expect(team.members.map((m) => m.id)).toEqual(['a'])
  })

  it('invites and revokes', async () => {
    const created = { invite: invite('i2'), accept_url: 'https://app/invite/tok' }
    const send = vi.spyOn(teamApi, 'invite').mockResolvedValue(created)
    vi.spyOn(teamApi, 'revokeInvite').mockResolvedValue(undefined)
    const team = useTeamStore()
    team.invites = [invite('i1')]
    await team.invite(' new.person ', 'admin')
    expect(send).toHaveBeenCalledWith('new.person', 'admin')
    expect(team.lastInvite).toEqual(created)
    expect(team.invites.map((i) => i.id)).toEqual(['i2', 'i1'])
    await team.revoke('i1')
    expect(team.invites.map((i) => i.id)).toEqual(['i2'])
  })
})
