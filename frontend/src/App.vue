<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from './components/AppShell.vue'
import { useOnline } from './composables/useOnline'
import { useAuthStore } from './stores/auth'
import { useOfflineQueueStore } from './stores/offlineQueue'

const route = useRoute()
const auth = useAuthStore()
const queue = useOfflineQueueStore()

/** FR-4.5: flush the offline capture queue at app start and on the `online` event. */
async function flushQueue(): Promise<void> {
  if (!auth.authenticated) {
    return
  }
  try {
    await queue.flush()
  } catch {
    // individual failures are recorded on the queue items
  }
}

useOnline(() => void flushQueue())

onMounted(async () => {
  try {
    await queue.load()
  } catch {
    // IndexedDB unavailable (e.g. private mode): capture still works online
  }
  await flushQueue()
})
</script>

<template>
  <RouterView v-if="route.meta.bare" />
  <AppShell v-else>
    <RouterView />
  </AppShell>
</template>
