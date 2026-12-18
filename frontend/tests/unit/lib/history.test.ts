import { describe, expect, it } from 'vitest'
import { HISTORY_LIMIT, createHistory } from '@/lib/history'

describe('history', () => {
  it('keeps 50 undo steps by default', () => {
    expect(HISTORY_LIMIT).toBe(50)
  })

  it('pushes, undoes and redoes', () => {
    const h = createHistory({ n: 0 })
    expect(h.canUndo).toBe(false)
    h.push({ n: 1 })
    h.push({ n: 2 })
    expect(h.present).toEqual({ n: 2 })
    expect(h.undoDepth).toBe(2)
    expect(h.undo()).toEqual({ n: 1 })
    expect(h.canRedo).toBe(true)
    expect(h.redo()).toEqual({ n: 2 })
    expect(h.canRedo).toBe(false)
  })

  it('clears the redo stack on a new push', () => {
    const h = createHistory(0)
    h.push(1)
    h.undo()
    h.push(5)
    expect(h.canRedo).toBe(false)
    expect(h.present).toBe(5)
  })

  it('is a no-op when nothing can be undone or redone', () => {
    const h = createHistory('a')
    expect(h.undo()).toBe('a')
    expect(h.redo()).toBe('a')
  })

  it('drops the oldest steps beyond the limit', () => {
    const h = createHistory(0, 3)
    for (let i = 1; i <= 5; i++) {
      h.push(i)
    }
    expect(h.undoDepth).toBe(3)
    h.undo()
    h.undo()
    expect(h.undo()).toBe(2)
    expect(h.canUndo).toBe(false)
  })

  it('resets and isolates snapshots from mutation', () => {
    const h = createHistory({ list: [1] })
    const snapshot = h.present
    snapshot.list.push(2)
    expect(h.present).toEqual({ list: [1] })
    h.push({ list: [3] })
    h.reset({ list: [9] })
    expect(h.canUndo).toBe(false)
    expect(h.canRedo).toBe(false)
    expect(h.present).toEqual({ list: [9] })
  })
})
