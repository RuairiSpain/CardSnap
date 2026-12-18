/** Debouncer with explicit flush/cancel, used for cell edit batches (400 ms) and template saves (1 s). */

export interface Debounced<A extends unknown[]> {
  call(...args: A): void
  flush(): void
  cancel(): void
  readonly pending: boolean
}

export function debounce<A extends unknown[]>(fn: (...args: A) => void, ms: number): Debounced<A> {
  let timer: ReturnType<typeof setTimeout> | null = null
  let lastArgs: A | null = null
  const run = (): void => {
    timer = null
    const args = lastArgs as A
    lastArgs = null
    fn(...args)
  }
  return {
    call(...args: A) {
      lastArgs = args
      if (timer !== null) {
        clearTimeout(timer)
      }
      timer = setTimeout(run, ms)
    },
    flush() {
      if (timer !== null) {
        clearTimeout(timer)
        run()
      }
    },
    cancel() {
      if (timer !== null) {
        clearTimeout(timer)
      }
      timer = null
      lastArgs = null
    },
    get pending() {
      return timer !== null
    }
  }
}
