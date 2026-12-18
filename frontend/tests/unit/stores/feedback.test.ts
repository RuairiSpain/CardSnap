import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { feedbackApi } from '@/api/endpoints/feedback'
import type { FeedbackItem } from '@/api/types'
import { promptKey } from '@/lib/feedbackPrompt'
import { useFeedbackStore } from '@/stores/feedback'

const ITEM: FeedbackItem = {
  id: 'f1',
  club_id: 'club-1',
  user_id: 'user-1',
  rating: 4,
  nps: 9,
  category: 'accuracy',
  comment: '<b>bold</b>',
  route: 'validation',
  app_version: '1.0.0',
  locale: 'en',
  status: 'new',
  created_at: '2026-05-01T00:00:00Z',
  updated_at: '2026-05-01T00:00:00Z'
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe('feedback store', () => {
  it('opens and closes the dialog, hiding the prompt', () => {
    const store = useFeedbackStore()
    store.promptVisible = true
    store.openDialog()
    expect(store.dialogOpen).toBe(true)
    expect(store.promptVisible).toBe(false)
    store.closeDialog()
    expect(store.dialogOpen).toBe(false)
  })

  it('loads and submits feedback', async () => {
    vi.spyOn(feedbackApi, 'list').mockResolvedValue({ items: [ITEM], next_cursor: 'n', prompt: { approved_scans: 0, last_submitted_at: null } })
    const store = useFeedbackStore()
    await store.load()
    expect(store.items).toHaveLength(1)
    expect(store.nextCursor).toBe('n')
    vi.spyOn(feedbackApi, 'create').mockResolvedValue({ ...ITEM, id: 'f2' })
    store.dialogOpen = true
    await store.submit({ rating: 5, category: 'other' })
    expect(store.items.map((i) => i.id)).toEqual(['f2', 'f1'])
    expect(store.dialogOpen).toBe(false)
    expect(store.submitting).toBe(false)
    vi.spyOn(feedbackApi, 'create').mockRejectedValueOnce(new Error('x'))
    await expect(store.submit({ rating: 5, category: 'other' })).rejects.toThrow('x')
    expect(store.submitting).toBe(false)
  })

  it('shows the prompt after 20 approved scans and remembers it for 60 days', async () => {
    const list = vi.spyOn(feedbackApi, 'list').mockResolvedValue({ items: [], next_cursor: null, prompt: { approved_scans: 25, last_submitted_at: null } })
    const store = useFeedbackStore()
    const now = new Date('2026-06-01T00:00:00Z')
    await expect(store.checkPrompt('user-1', now)).resolves.toBe(true)
    expect(localStorage.getItem(promptKey('user-1'))).toBe(now.toISOString())
    await expect(store.checkPrompt('user-1', new Date('2026-06-10T00:00:00Z'))).resolves.toBe(false)
    store.promptVisible = true
    store.dismissPrompt()
    expect(store.promptVisible).toBe(false)
    list.mockRejectedValueOnce(new Error('offline'))
    await expect(store.checkPrompt('user-2')).resolves.toBe(false)
  })
})
