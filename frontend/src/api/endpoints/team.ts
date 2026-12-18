import { api } from '../client'
import type { Invite, InviteAccepted, InviteCreated, InviteLookup, ItemsResponse, Member, Role } from '../types'

export const teamApi = {
  members: async (): Promise<Member[]> => (await api.get<ItemsResponse<Member>>('/members')).items,
  updateMember: (membershipId: string, role: Role) => api.patch<Member>(`/members/${membershipId}`, { role }),
  removeMember: (membershipId: string) => api.del(`/members/${membershipId}`),
  invites: async (): Promise<Invite[]> => (await api.get<ItemsResponse<Invite>>('/invites')).items,
  invite: (email: string, role: Role) => api.post<InviteCreated>('/invites', { email, role }),
  revokeInvite: (inviteId: string) => api.del(`/invites/${inviteId}`),
  lookupInvite: (token: string) =>
    api.get<InviteLookup>('/invites/lookup', { query: { token }, auth: false, tenant: false }),
  acceptInvite: (token: string) => api.post<InviteAccepted>('/invites/accept', { token }, { tenant: false })
}
