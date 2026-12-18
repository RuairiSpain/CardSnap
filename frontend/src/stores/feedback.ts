import { defineStore } from 'pinia'
import { ref } from 'vue'
import { feedbackApi } from '../api/endpoints/feedback'
import type { FeedbackCreate, FeedbackItem } from '../api/types'
import { readLastPrompted, rememberPrompted, shouldPrompt, type KeyValueStore } from '../lib/feedbackPrompt'

function storage(): KeyValueStore | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null
  }
}

/** Feedback dialog state, own submissions and the gentle periodic prompt (ADR-0028). */
export const useFeedbackStore = defineStore('feedback', () => {
  const dialogOpen = ref(false)
  const promptVisible = ref(false)
  const items = ref<FeedbackItem[]>([])
  const nextCursor = ref<string | null>(null)
  const submitting = ref(false)

  function openDialog(): void {
    promptVisible.value = false
    dialogOpen.value = true
  }

  function closeDialog(): void {
    dialogOpen.value = false
  }

  async function load(): Promise<void> {
    const page = await feedbackApi.list({ limit: 20 })
    items.value = page.items
    nextCursor.value = page.next_cursor
  }

  async function submit(body: FeedbackCreate): Promise<FeedbackItem> {
    submitting.value = true
    try {
      const created = await feedbackApi.create(body)
      items.value = [created, ...items.value]
      dialogOpen.value = false
      return created
    } finally {
      submitting.value = false
    }
  }

  /** Called once per club visit; network errors keep the prompt hidden. */
  async function checkPrompt(userId: string, now: Date = new Date()): Promise<boolean> {
    try {
      const page = await feedbackApi.list({ limit: 1 })
      const show = shouldPrompt({
        approvedScans: page.prompt.approved_scans,
        lastSubmittedAt: page.prompt.last_submitted_at,
        lastPromptedAt: readLastPrompted(storage(), userId),
        now
      })
      if (show) {
        rememberPrompted(storage(), userId, now)
      }
      promptVisible.value = show
      return show
    } catch {
      promptVisible.value = false
      return false
    }
  }

  function dismissPrompt(): void {
    promptVisible.value = false
  }

  return {
    dialogOpen,
    promptVisible,
    items,
    nextCursor,
    submitting,
    openDialog,
    closeDialog,
    load,
    submit,
    checkPrompt,
    dismissPrompt
  }
})
