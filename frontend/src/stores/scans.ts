import { defineStore } from 'pinia'
import { ref } from 'vue'
import { scansApi } from '../api/endpoints/scans'
import type { ScanCounts, ScanFilters, ScanStatus, ScanSummary } from '../api/types'

export interface QueueFilters {
  status: ScanStatus[]
  competition_id: string
  course_id: string
  from: string
  to: string
  q: string
}

export const PAGE_SIZE = 50

export function emptyFilters(): QueueFilters {
  return { status: ['needs_review'], competition_id: '', course_id: '', from: '', to: '', q: '' }
}

export function toApiFilters(filters: QueueFilters, cursor?: string): ScanFilters {
  return {
    status: filters.status.length ? filters.status : undefined,
    competition_id: filters.competition_id || undefined,
    course_id: filters.course_id || undefined,
    from: filters.from || undefined,
    to: filters.to || undefined,
    q: filters.q.trim() || undefined,
    limit: PAGE_SIZE,
    cursor
  }
}

export const useScansStore = defineStore('scans', () => {
  const filters = ref<QueueFilters>(emptyFilters())
  const items = ref<ScanSummary[]>([])
  const nextCursor = ref<string | null>(null)
  const counts = ref<ScanCounts | null>(null)
  const loading = ref(false)

  async function load(): Promise<void> {
    loading.value = true
    try {
      const page = await scansApi.list(toApiFilters(filters.value))
      items.value = page.items
      nextCursor.value = page.next_cursor
    } finally {
      loading.value = false
    }
  }

  async function loadMore(): Promise<void> {
    if (!nextCursor.value) {
      return
    }
    loading.value = true
    try {
      const page = await scansApi.list(toApiFilters(filters.value, nextCursor.value))
      items.value = [...items.value, ...page.items]
      nextCursor.value = page.next_cursor
    } finally {
      loading.value = false
    }
  }

  async function loadCounts(): Promise<ScanCounts> {
    counts.value = await scansApi.counts()
    return counts.value
  }

  function toggleStatus(status: ScanStatus): void {
    const current = filters.value.status
    filters.value.status = current.includes(status) ? current.filter((s) => s !== status) : [...current, status]
  }

  function resetFilters(): void {
    filters.value = emptyFilters()
  }

  return { filters, items, nextCursor, counts, loading, load, loadMore, loadCounts, toggleStatus, resetFilters }
})
