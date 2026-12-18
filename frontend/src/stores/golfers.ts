import { defineStore } from 'pinia'
import { ref } from 'vue'
import { golfersApi } from '../api/endpoints/golfers'
import type {
  Golfer,
  GolferImportResult,
  GolferUpdate,
  GolferWrite,
  HandicapHistoryCreate,
  HandicapHistoryEntry,
  Round
} from '../api/types'
import { downloadBlob } from '../lib/download'

export const useGolfersStore = defineStore('golfers', () => {
  const items = ref<Golfer[]>([])
  const nextCursor = ref<string | null>(null)
  const query = ref('')
  const activeOnly = ref(true)
  const loading = ref(false)
  const current = ref<Golfer | null>(null)
  const history = ref<HandicapHistoryEntry[]>([])
  const rounds = ref<Round[]>([])
  const roundsCursor = ref<string | null>(null)

  async function search(): Promise<void> {
    loading.value = true
    try {
      const page = await golfersApi.list({
        q: query.value.trim() || undefined,
        active: activeOnly.value ? true : undefined,
        limit: 50
      })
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
    const page = await golfersApi.list({
      q: query.value.trim() || undefined,
      active: activeOnly.value ? true : undefined,
      limit: 50,
      cursor: nextCursor.value
    })
    items.value = [...items.value, ...page.items]
    nextCursor.value = page.next_cursor
  }

  async function create(body: GolferWrite): Promise<Golfer> {
    const golfer = await golfersApi.create(body)
    items.value = [...items.value, golfer].sort((a, b) => a.display_name.localeCompare(b.display_name))
    return golfer
  }

  async function open(golferId: string): Promise<void> {
    const [golfer, entries, page] = await Promise.all([
      golfersApi.get(golferId),
      golfersApi.history(golferId),
      golfersApi.rounds(golferId, { limit: 50 })
    ])
    current.value = golfer
    history.value = entries
    rounds.value = page.items
    roundsCursor.value = page.next_cursor
  }

  async function loadMoreRounds(): Promise<void> {
    const golfer = current.value
    if (!golfer || !roundsCursor.value) {
      return
    }
    const page = await golfersApi.rounds(golfer.id, { limit: 50, cursor: roundsCursor.value })
    rounds.value = [...rounds.value, ...page.items]
    roundsCursor.value = page.next_cursor
  }

  async function update(body: GolferUpdate): Promise<void> {
    const golfer = current.value as Golfer
    current.value = await golfersApi.update(golfer.id, body)
  }

  async function addAlias(alias: string): Promise<void> {
    const golfer = current.value as Golfer
    const created = await golfersApi.addAlias(golfer.id, alias.trim())
    current.value = { ...golfer, aliases: [...golfer.aliases, created] }
  }

  async function removeAlias(aliasId: string): Promise<void> {
    const golfer = current.value as Golfer
    await golfersApi.removeAlias(golfer.id, aliasId)
    current.value = { ...golfer, aliases: golfer.aliases.filter((a) => a.id !== aliasId) }
  }

  async function addHistory(body: HandicapHistoryCreate): Promise<void> {
    const golfer = current.value as Golfer
    await golfersApi.addHistory(golfer.id, body)
    const [refreshed, entries] = await Promise.all([golfersApi.get(golfer.id), golfersApi.history(golfer.id)])
    current.value = refreshed
    history.value = entries
  }

  async function exportData(): Promise<void> {
    const golfer = current.value as Golfer
    const data = await golfersApi.exportData(golfer.id)
    downloadBlob(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), `golfer-${golfer.id}.json`)
  }

  async function erase(): Promise<void> {
    const golfer = current.value as Golfer
    current.value = await golfersApi.erase(golfer.id)
    history.value = []
  }

  function importCsv(file: File): Promise<GolferImportResult> {
    return golfersApi.importCsv(file, file.name)
  }

  return {
    items,
    nextCursor,
    query,
    activeOnly,
    loading,
    current,
    history,
    rounds,
    roundsCursor,
    search,
    loadMore,
    create,
    open,
    loadMoreRounds,
    update,
    addAlias,
    removeAlias,
    addHistory,
    exportData,
    erase,
    importCsv
  }
})
