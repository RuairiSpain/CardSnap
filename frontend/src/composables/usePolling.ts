import { onBeforeUnmount, ref } from 'vue'

/** Run `task` every `intervalMs` while active; pauses while the tab is hidden; stops on unmount. */
export function usePolling(task: () => Promise<unknown>, intervalMs = 3000) {
  const active = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null

  const schedule = (): void => {
    timer = setTimeout(tick, intervalMs)
  }

  async function tick(): Promise<void> {
    timer = null
    if (!active.value) {
      return
    }
    if (document.visibilityState !== 'hidden') {
      try {
        await task()
      } catch {
        // transient failures are retried on the next tick
      }
    }
    if (active.value) {
      schedule()
    }
  }

  function start(): void {
    if (active.value) {
      return
    }
    active.value = true
    schedule()
  }

  function stop(): void {
    active.value = false
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
  }

  onBeforeUnmount(stop)

  return { active, start, stop }
}
