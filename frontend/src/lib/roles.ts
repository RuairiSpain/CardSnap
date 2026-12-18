import type { Role } from '../api/types'

const RANK: Record<Role, number> = { staff: 1, admin: 2, owner: 3 }

/** owner ⊇ admin ⊇ staff (API §0.2). */
export function roleAtLeast(role: Role | null | undefined, min: Role): boolean {
  return role ? RANK[role] >= RANK[min] : false
}

/** Roles a user with `actor` may assign: only owners may grant owner (FR-1.4). */
export function assignableRoles(actor: Role | null | undefined): Role[] {
  if (actor === 'owner') {
    return ['owner', 'admin', 'staff']
  }
  return actor === 'admin' ? ['admin', 'staff'] : []
}
