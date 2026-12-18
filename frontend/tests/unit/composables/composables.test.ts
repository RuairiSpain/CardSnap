import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { ApiError } from '@/api/client'
import { useAsync, useErrorText } from '@/composables/useAsync'
import { cameraSupported, useCamera } from '@/composables/useCamera'
import { useImageQuality } from '@/composables/useImageQuality'
import { useKeyboardGrid } from '@/composables/useKeyboardGrid'
import { useLocaleFormat } from '@/composables/useLocaleFormat'
import { useOnline } from '@/composables/useOnline'
import { usePolling } from '@/composables/usePolling'
import { useTemplateLabels } from '@/composables/useTemplateLabels'
import * as image from '@/lib/image'
import { useClubStore } from '@/stores/club'
import { useUiStore } from '@/stores/ui'
import { makeClub } from '../../fixtures'

/** Mounts a component that runs `setup` and exposes its return value. */
function withSetup<T>(setup: () => T): { result: T; unmount: () => void } {
  let result!: T
  const wrapper = mount(
    defineComponent({
      setup() {
        result = setup()
        return () => h('div')
      }
    }),
    { global: { plugins: [createPinia()] } }
  )
  return { result, unmount: () => wrapper.unmount() }
}

beforeEach(() => setActivePinia(createPinia()))

describe('useOnline', () => {
  it('tracks online/offline events and calls back when back online', () => {
    const onOnline = vi.fn()
    const { result, unmount } = withSetup(() => useOnline(onOnline))
    window.dispatchEvent(new Event('offline'))
    expect(result.value).toBe(false)
    window.dispatchEvent(new Event('online'))
    expect(result.value).toBe(true)
    expect(onOnline).toHaveBeenCalledTimes(1)
    unmount()
    window.dispatchEvent(new Event('offline'))
    expect(result.value).toBe(true)
  })

  it('works without a callback', () => {
    const { result } = withSetup(() => useOnline())
    window.dispatchEvent(new Event('online'))
    expect(result.value).toBe(true)
  })
})

describe('useCamera', () => {
  function mockMedia(getUserMedia: unknown) {
    Object.defineProperty(navigator, 'mediaDevices', { value: getUserMedia ? { getUserMedia } : undefined, configurable: true })
  }

  it('reports unsupported browsers', async () => {
    mockMedia(undefined)
    expect(cameraSupported()).toBe(false)
    const { result } = withSetup(() => useCamera())
    expect(await result.start(document.createElement('video'))).toBe(false)
    expect(result.error.value).toBe('camera_unsupported')
  })

  it('starts the rear camera and stops tracks on unmount', async () => {
    const stop = vi.fn()
    const stream = Object.assign(new MediaStream(), { getTracks: () => [{ stop }] })
    const getUserMedia = vi.fn(async () => stream)
    mockMedia(getUserMedia)
    const { result, unmount } = withSetup(() => useCamera())
    const video = document.createElement('video')
    video.play = vi.fn(async () => undefined)
    expect(await result.start(video)).toBe(true)
    expect((getUserMedia.mock.calls[0] as unknown as [MediaStreamConstraints])[0].video).toMatchObject({ facingMode: { ideal: 'environment' } })
    expect(result.stream.value).toBe(stream)
    unmount()
    expect(stop).toHaveBeenCalled()
    expect(result.stream.value).toBeNull()
  })

  it('maps permission and other failures', async () => {
    const denied = Object.assign(new Error('no'), { name: 'NotAllowedError' })
    mockMedia(vi.fn().mockRejectedValueOnce(denied).mockRejectedValueOnce(new Error('x')).mockRejectedValueOnce('weird'))
    const { result } = withSetup(() => useCamera())
    const video = document.createElement('video')
    await result.start(video)
    expect(result.error.value).toBe('camera_denied')
    await result.start(video)
    expect(result.error.value).toBe('camera_failed')
    await result.start(video)
    expect(result.error.value).toBe('camera_failed')
    expect(result.starting.value).toBe(false)
    result.stop()
  })
})

describe('useImageQuality', () => {
  const prepared = {
    blob: new Blob(['j'], { type: 'image/jpeg' }),
    width: 2000,
    height: 1250,
    analysis: { data: new Uint8ClampedArray(4 * 4 * 4).fill(128), width: 4, height: 4 } as unknown as ImageData
  }

  it('analyzes drawable sources and blobs', async () => {
    vi.spyOn(image, 'prepareImage').mockResolvedValue(prepared)
    vi.spyOn(image, 'loadImageFromBlob').mockResolvedValue({ width: 10, height: 10 } as HTMLImageElement)
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:preview')
    const { result } = withSetup(() => useImageQuality())
    const fromSource = await result.analyze({ width: 10, height: 10 } as never)
    expect(fromSource?.quality.blurry).toBe(true)
    expect(fromSource?.previewUrl).toBe('blob:preview')
    const fromBlob = await result.analyze(new Blob(['x']))
    expect(fromBlob?.width).toBe(2000)
    expect(image.loadImageFromBlob).toHaveBeenCalled()
    expect(result.busy.value).toBe(false)
  })

  it('reports failures', async () => {
    vi.spyOn(image, 'prepareImage').mockRejectedValueOnce(new Error('canvas_unsupported')).mockRejectedValueOnce('odd')
    const { result } = withSetup(() => useImageQuality())
    expect(await result.analyze({} as never)).toBeNull()
    expect(result.error.value).toBe('canvas_unsupported')
    await result.analyze({} as never)
    expect(result.error.value).toBe('image_load_failed')
  })
})

describe('useKeyboardGrid', () => {
  function setup(navigable: (pos: { row: number; col: number }) => boolean = () => true) {
    const onMove = vi.fn()
    const onEscape = vi.fn()
    const grid = useKeyboardGrid({ rows: ref(2), cols: ref(3), isNavigable: navigable, onMove, onEscape })
    return { grid, onMove, onEscape }
  }

  it('moves with keys and prevents the default action', () => {
    const { grid, onMove } = setup()
    const event = new KeyboardEvent('keydown', { key: 'Tab', cancelable: true })
    grid.onKeydown(event, { row: 0, col: 0 })
    expect(onMove).toHaveBeenCalledWith({ row: 0, col: 1 })
    expect(event.defaultPrevented).toBe(true)
    expect(grid.active.value).toEqual({ row: 0, col: 1 })
    grid.setActive({ row: 1, col: 1 })
    expect(grid.active.value).toEqual({ row: 1, col: 1 })
  })

  it('restores on Escape and lets unhandled keys through', () => {
    const { grid, onMove, onEscape } = setup()
    grid.onKeydown(new KeyboardEvent('keydown', { key: 'Escape' }), { row: 1, col: 2 })
    expect(onEscape).toHaveBeenCalledWith({ row: 1, col: 2 })
    const letter = new KeyboardEvent('keydown', { key: '5', cancelable: true })
    grid.onKeydown(letter, { row: 0, col: 0 })
    expect(letter.defaultPrevented).toBe(false)
    grid.onKeydown(new KeyboardEvent('keydown', { key: 'ArrowUp' }), { row: 0, col: 0 })
    expect(onMove).not.toHaveBeenCalled()
  })

  it('skips positions without cells and stops at the end', () => {
    const { grid, onMove } = setup((pos) => pos.col !== 1)
    grid.onKeydown(new KeyboardEvent('keydown', { key: 'Tab' }), { row: 0, col: 0 })
    expect(onMove).toHaveBeenCalledWith({ row: 0, col: 2 })
    const none = setup(() => false)
    none.grid.onKeydown(new KeyboardEvent('keydown', { key: 'Tab' }), { row: 0, col: 0 })
    expect(none.onMove).not.toHaveBeenCalled()
  })
})

describe('usePolling', () => {
  it('polls while active, pauses while hidden and stops on unmount', async () => {
    vi.useFakeTimers()
    const task = vi.fn(async () => undefined)
    const { result, unmount } = withSetup(() => usePolling(task, 1000))
    result.start()
    result.start()
    await vi.advanceTimersByTimeAsync(1000)
    expect(task).toHaveBeenCalledTimes(1)
    Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true })
    await vi.advanceTimersByTimeAsync(1000)
    expect(task).toHaveBeenCalledTimes(1)
    Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true })
    task.mockRejectedValueOnce(new Error('x'))
    await vi.advanceTimersByTimeAsync(1000)
    await vi.advanceTimersByTimeAsync(1000)
    expect(task).toHaveBeenCalledTimes(3)
    unmount()
    await vi.advanceTimersByTimeAsync(5000)
    expect(task).toHaveBeenCalledTimes(3)
    expect(result.active.value).toBe(false)
    vi.useRealTimers()
  })

  it('stops between ticks and when stopped mid-task', async () => {
    vi.useFakeTimers()
    let stopFn: () => void = () => undefined
    const task = vi.fn(async () => stopFn())
    const { result } = withSetup(() => usePolling(task, 100))
    stopFn = result.stop
    result.stop()
    result.start()
    await vi.advanceTimersByTimeAsync(100)
    await vi.advanceTimersByTimeAsync(500)
    expect(task).toHaveBeenCalledTimes(1)
    vi.useRealTimers()
  })

  it('ignores a stale tick after stop', async () => {
    vi.useFakeTimers()
    const task = vi.fn(async () => undefined)
    const { result } = withSetup(() => usePolling(task))
    result.start()
    const clear = vi.spyOn(globalThis, 'clearTimeout').mockImplementation(() => undefined)
    result.stop()
    clear.mockRestore()
    await vi.advanceTimersByTimeAsync(3000)
    expect(task).not.toHaveBeenCalled()
    vi.useRealTimers()
  })
})

describe('useLocaleFormat', () => {
  it('formats with the current locale and club settings', () => {
    const { result } = withSetup(() => {
      useClubStore().club = makeClub()
      return useLocaleFormat()
    })
    expect(result.number(1234)).toBe('1,234')
    expect(result.decimal1(6.4)).toBe('6.4')
    expect(result.percent(0.5, 0)).toBe('50%')
    expect(result.money(6900, 'EUR')).toBe('€69')
    expect(result.handicap(-1.2)).toBe('+1.2')
    expect(result.date('2026-05-01')).toBe('May 1, 2026')
    expect(result.dateTime('2026-05-01T09:30:00Z')).toMatch(/11:30/)
    expect(result.period('2026-05')).toBe('May 2026')
    expect(result.period('trial')).toBe('Trial')
    expect(result.length(402, 'yards')).toBe('368 m')
  })
})

describe('useAsync and useErrorText', () => {
  it('tracks loading, returns results and shows success toasts', async () => {
    const { result } = withSetup(() => useAsync())
    const value = await result.run(async () => 42, { success: 'common.saved' })
    expect(value).toBe(42)
    expect(useUiStore().toasts[0]?.key).toBe('common.saved')
    expect(result.loading.value).toBe(false)
  })

  it('captures errors, optionally as translated toasts with the request id', async () => {
    const { result } = withSetup(() => useAsync())
    const error = new ApiError({ code: 'scan_not_found', status: 404, requestId: 'req-9' })
    expect(await result.run(async () => Promise.reject(error))).toBeUndefined()
    expect(result.error.value).toBe(error)
    expect(useUiStore().toasts).toHaveLength(0)
    await result.run(async () => Promise.reject(error), { toast: true })
    expect(useUiStore().toasts[0]).toMatchObject({ text: 'Scan not found.', requestId: 'req-9', kind: 'error' })
  })

  it('translates error text', () => {
    const { result } = withSetup(() => useErrorText())
    expect(result.message(new ApiError({ code: 'last_owner', status: 409 }))).toBe('A club must keep at least one owner.')
    expect(result.requestId(new Error('x'))).toBeNull()
  })
})

describe('useTemplateLabels', () => {
  it('labels line roles, positions and field keys', () => {
    const { result } = withSetup(() => useTemplateLabels(() => [{ id: 't1', name: 'White' }]))
    expect(result.lineLabel('hole')).toBe('Hole numbers')
    expect(result.lineLabel('yards:unassigned')).toBe('Lengths (tee not assigned)')
    expect(result.lineLabel('yards:t1')).toBe('Lengths (White)')
    expect(result.lineLabel('yards:gone')).toBe('Lengths (unknown tee)')
    expect(result.lineLabel('score:2')).toBe('Player 2 strokes')
    expect(result.positionLabel('out')).toBe('Out')
    expect(result.positionLabel('h7')).toBe('Hole 7')
    expect(result.fieldLabel('marker_signature')).toBe('Marker signature')
    expect(result.fieldLabel('player_signature:3')).toBe('Player 3 signature')
    expect(result.fieldLabel('custom:tee-time')).toBe('Custom: tee-time')
  })

  it('works without tees and tolerates odd roles', () => {
    const { result } = withSetup(() => useTemplateLabels())
    expect(result.lineLabel('yards:x')).toBe('Lengths (unknown tee)')
    expect(result.lineLabel('par')).toBe('Par')
    expect(result.lineLabel('points')).toBe('Player  points')
    expect(result.fieldLabel('hcp')).toBe('Player  handicap')
  })
})
