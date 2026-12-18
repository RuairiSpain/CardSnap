import 'fake-indexeddb/auto'
import { config } from '@vue/test-utils'
import { afterEach, beforeEach } from 'vitest'
import { defineComponent, h } from 'vue'
import { Storage } from 'happy-dom'
import { i18n, setLocale } from '@/i18n'

/** Konva stand-ins: render a div carrying the config; listeners fall through so tests can $emit Konva events. */
function konvaStub(name: string) {
  return defineComponent({
    name,
    inheritAttrs: true,
    props: { config: { type: Object, default: () => ({}) } },
    setup(props, { slots }) {
      return () => h('div', { 'data-konva': name, 'data-config': JSON.stringify(props.config, (k, v) => (k === 'image' ? 'img' : v)) }, slots.default?.())
    }
  })
}

export const KonvaStubs = {
  'v-stage': konvaStub('VStage'),
  'v-layer': konvaStub('VLayer'),
  'v-image': konvaStub('VImage'),
  'v-line': konvaStub('VLine'),
  'v-rect': konvaStub('VRect'),
  'v-text': konvaStub('VText')
}

config.global.plugins = [i18n]
config.global.stubs = { ...KonvaStubs }

// Node's Web Storage globals must not shadow the per-test browser storage.
Object.defineProperties(globalThis, {
  localStorage: { configurable: true, value: new Storage() },
  sessionStorage: { configurable: true, value: new Storage() }
})

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  setLocale('en')
})

afterEach(() => {
  document.body.innerHTML = ''
})
