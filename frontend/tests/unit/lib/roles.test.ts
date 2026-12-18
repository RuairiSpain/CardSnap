import { describe, expect, it } from 'vitest'
import { assignableRoles, roleAtLeast } from '@/lib/roles'

describe('roles', () => {
  it('compares cumulative roles', () => {
    expect(roleAtLeast(null, 'staff')).toBe(false)
    expect(roleAtLeast(undefined, 'staff')).toBe(false)
    expect(roleAtLeast('staff', 'admin')).toBe(false)
    expect(roleAtLeast('admin', 'staff')).toBe(true)
    expect(roleAtLeast('owner', 'owner')).toBe(true)
  })

  it('only lets owners grant owner', () => {
    expect(assignableRoles('owner')).toEqual(['owner', 'admin', 'staff'])
    expect(assignableRoles('admin')).toEqual(['admin', 'staff'])
    expect(assignableRoles('staff')).toEqual([])
    expect(assignableRoles(null)).toEqual([])
  })
})
