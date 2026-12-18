import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { scansApi } from '@/api/endpoints/scans'
import { PAGE_SIZE, emptyFilters, toApiFilters, useScansStore } from '@/stores/scans'
import { makeSummary } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

describe('scan filters', () => {
  it('defaults to cards needing review', () => {
    expect(emptyFilters().status).toEqual(['needs_review'])
  })

  it('converts UI filters to API params, dropping blanks', () => {
    expect(toApiFilters(emptyFilters())).toEqual({
      status: ['needs_review'],
      competition_id: undefined,
      course_id: undefined,
      from: undefined,
      to: undefined,
      q: undefined,
      limit: PAGE_SIZE,
      cursor: undefined
    })
    const full = toApiFilters(
      { status: [], competition_id: 'k', course_id: 'c', from: '2026-01-01', to: '2026-02-01', q: ' Ana ' },
      'cur'
    )
    expect(full).toMatchObject({ status: undefined, competition_id: 'k', course_id: 'c', q: 'Ana', cursor: 'cur' })
  })
})

describe('scans store', () => {
  it('loads a page and more pages', async () => {
    const list = vi
      .spyOn(scansApi, 'list')
      .mockResolvedValueOnce({ items: [makeSummary({ id: 'a' })], next_cursor: 'c2' })
      .mockResolvedValueOnce({ items: [makeSummary({ id: 'b' })], next_cursor: null })
    const scans = useScansStore()
    await scans.load()
    expect(scans.items.map((s) => s.id)).toEqual(['a'])
    await scans.loadMore()
    expect(scans.items.map((s) => s.id)).toEqual(['a', 'b'])
    expect(list.mock.calls[1]?.[0]?.cursor).toBe('c2')
    await scans.loadMore()
    expect(list).toHaveBeenCalledTimes(2)
    expect(scans.loading).toBe(false)
  })

  it('resets loading after failures', async () => {
    vi.spyOn(scansApi, 'list').mockRejectedValue(new Error('x'))
    const scans = useScansStore()
    await expect(scans.load()).rejects.toThrow('x')
    expect(scans.loading).toBe(false)
    scans.nextCursor = 'c'
    await expect(scans.loadMore()).rejects.toThrow('x')
    expect(scans.loading).toBe(false)
  })

  it('loads counts and toggles status filters', async () => {
    vi.spyOn(scansApi, 'counts').mockResolvedValue({
      uploaded: 0,
      processing: 1,
      needs_review: 5,
      auto_approved: 0,
      approved: 40,
      rejected: 0,
      failed: 0
    })
    const scans = useScansStore()
    await scans.loadCounts()
    expect(scans.counts?.approved).toBe(40)
    scans.toggleStatus('failed')
    expect(scans.filters.status).toEqual(['needs_review', 'failed'])
    scans.toggleStatus('needs_review')
    expect(scans.filters.status).toEqual(['failed'])
    scans.filters.q = 'x'
    scans.resetFilters()
    expect(scans.filters.q).toBe('')
  })
})
