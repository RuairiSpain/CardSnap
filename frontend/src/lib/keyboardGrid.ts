/** Pure keyboard navigation for the validation score grid (FR-5.2). Rows = players, cols = holes. */

export interface GridPos {
  row: number
  col: number
}

export interface GridKey {
  key: string
  shiftKey?: boolean
}

/**
 * Returns the next position, or null when the key is not handled (or would leave the grid, so the browser's
 * default Tab behaviour can move focus out of the grid).
 */
export function nextPosition(pos: GridPos, event: GridKey, rows: number, cols: number): GridPos | null {
  if (rows < 1 || cols < 1) {
    return null
  }
  const index = pos.row * cols + pos.col
  const last = rows * cols - 1
  switch (event.key) {
    case 'Tab': {
      const target = event.shiftKey ? index - 1 : index + 1
      if (target < 0 || target > last) {
        return null
      }
      return { row: Math.floor(target / cols), col: target % cols }
    }
    case 'Enter': {
      if (pos.row < rows - 1) {
        return { row: pos.row + 1, col: pos.col }
      }
      return pos.col < cols - 1 ? { row: 0, col: pos.col + 1 } : null
    }
    case 'ArrowUp':
      return { row: Math.max(0, pos.row - 1), col: pos.col }
    case 'ArrowDown':
      return { row: Math.min(rows - 1, pos.row + 1), col: pos.col }
    case 'ArrowLeft':
      return { row: pos.row, col: Math.max(0, pos.col - 1) }
    case 'ArrowRight':
      return { row: pos.row, col: Math.min(cols - 1, pos.col + 1) }
    default:
      return null
  }
}
