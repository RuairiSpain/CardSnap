import { defineStore } from 'pinia'
import { ref } from 'vue'
import { teamApi } from '../api/endpoints/team'
import type { Invite, InviteCreated, Member, Role } from '../api/types'

export const useTeamStore = defineStore('team', () => {
  const members = ref<Member[]>([])
  const invites = ref<Invite[]>([])
  const lastInvite = ref<InviteCreated | null>(null)

  async function load(): Promise<void> {
    const [m, i] = await Promise.all([teamApi.members(), teamApi.invites()])
    members.value = m
    invites.value = i
  }

  async function changeRole(membershipId: string, role: Role): Promise<void> {
    const updated = await teamApi.updateMember(membershipId, role)
    members.value = members.value.map((m) => (m.id === membershipId ? updated : m))
  }

  async function removeMember(membershipId: string): Promise<void> {
    await teamApi.removeMember(membershipId)
    members.value = members.value.filter((m) => m.id !== membershipId)
  }

  async function invite(email: string, role: Role): Promise<InviteCreated> {
    const created = await teamApi.invite(email.trim(), role)
    invites.value = [created.invite, ...invites.value]
    lastInvite.value = created
    return created
  }

  async function revoke(inviteId: string): Promise<void> {
    await teamApi.revokeInvite(inviteId)
    invites.value = invites.value.filter((i) => i.id !== inviteId)
  }

  return { members, invites, lastInvite, load, changeRole, removeMember, invite, revoke }
})
