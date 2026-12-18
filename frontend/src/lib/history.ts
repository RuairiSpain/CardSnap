/** Bounded undo/redo stack of immutable snapshots (template editor: 50 steps, SPEC §6.1). */

export const HISTORY_LIMIT = 50

export interface History<T> {
  readonly present: T
  readonly canUndo: boolean
  readonly canRedo: boolean
  readonly undoDepth: number
  push(state: T): void
  undo(): T
  redo(): T
  reset(state: T): void
}

function clone<T>(value: T): T {
  return structuredClone(value)
}

export function createHistory<T>(initial: T, limit = HISTORY_LIMIT): History<T> {
  let past: T[] = []
  let present = clone(initial)
  let future: T[] = []
  return {
    get present() {
      return clone(present)
    },
    get canUndo() {
      return past.length > 0
    },
    get canRedo() {
      return future.length > 0
    },
    get undoDepth() {
      return past.length
    },
    push(state: T) {
      past.push(present)
      if (past.length > limit) {
        past = past.slice(past.length - limit)
      }
      present = clone(state)
      future = []
    },
    undo() {
      const previous = past.pop()
      if (previous !== undefined) {
        future.push(present)
        present = previous
      }
      return clone(present)
    },
    redo() {
      const next = future.pop()
      if (next !== undefined) {
        past.push(present)
        present = next
      }
      return clone(present)
    },
    reset(state: T) {
      past = []
      future = []
      present = clone(state)
    }
  }
}
