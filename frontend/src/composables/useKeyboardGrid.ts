/** Keyboard navigation for the score grid (FR-5.2) on top of the pure `nextPosition`. */
import { ref, type Ref } from 'vue'
import { nextPosition, type GridPos } from '../lib/keyboardGrid'

export interface KeyboardGridOptions {
  rows: Ref<number>
  cols: Ref<number>
  /** Positions without an editable cell are skipped in the key's direction. */
  isNavigable: (pos: GridPos) => boolean
  onMove: (pos: GridPos) => void
  onEscape: (pos: GridPos) => void
}

export function useKeyboardGrid(options: KeyboardGridOptions) {
  const active = ref<GridPos>({ row: 0, col: 0 })

  function setActive(pos: GridPos): void {
    active.value = pos
  }

  /** Tab/Enter move monotonically and arrows stop at the edge, so this loop always terminates. */
  function target(pos: GridPos, event: KeyboardEvent): GridPos | null {
    let current: GridPos = pos
    for (;;) {
      const next = nextPosition(current, event, options.rows.value, options.cols.value)
      if (!next || (next.row === current.row && next.col === current.col)) {
        return null
      }
      if (options.isNavigable(next)) {
        return next
      }
      current = next
    }
  }

  function onKeydown(event: KeyboardEvent, pos: GridPos): void {
    if (event.key === 'Escape') {
      event.preventDefault()
      options.onEscape(pos)
      return
    }
    const next = target(pos, event)
    if (!next) {
      return
    }
    event.preventDefault()
    active.value = next
    options.onMove(next)
  }

  return { active, setActive, onKeydown }
}
