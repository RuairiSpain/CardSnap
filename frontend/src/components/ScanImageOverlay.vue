<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ScanCell, ScanImage } from '../api/types'
import { BAND_COLORS, BAND_GLYPH, bandFill } from '../lib/bands'
import { toPixels } from '../lib/geometry'

const props = defineProps<{ image: ScanImage; cells: ScanCell[]; focusedCellId: string | null }>()
const emit = defineEmits<{ select: [cellId: string]; scale: [scale: number] }>()
const { t } = useI18n()

const container = ref<HTMLElement | null>(null)
const width = ref(0)
const htmlImage = ref<HTMLImageElement | null>(null)
const loadFailed = ref(false)

const scale = computed(() => (width.value > 0 ? width.value / props.image.width : 0))
const height = computed(() => Math.round(props.image.height * scale.value))

const polygons = computed(() =>
  props.cells
    .filter((c) => c.polygon !== null)
    .map((cell) => {
      const points = toPixels(cell.polygon ?? [], width.value, height.value)
      const focused = cell.id === props.focusedCellId
      return {
        cell,
        line: {
          points,
          closed: true,
          fill: bandFill(cell.band),
          stroke: focused ? '#0D47A1' : BAND_COLORS[cell.band],
          strokeWidth: focused ? 3 : 1
        },
        glyph: {
          x: (points[0] ?? 0) + 1,
          y: (points[1] ?? 0) + 1,
          text: cell.band === 'green' ? '' : BAND_GLYPH[cell.band],
          fontSize: 11,
          fontStyle: 'bold',
          fill: '#000000',
          listening: false
        }
      }
    })
)

function measure(): void {
  width.value = container.value?.clientWidth ?? 0
  emit('scale', scale.value)
}

function loadImage(url: string): void {
  loadFailed.value = false
  const img = new Image()
  img.crossOrigin = 'anonymous'
  img.onload = () => {
    htmlImage.value = img
  }
  img.onerror = () => {
    loadFailed.value = true
  }
  img.src = url
}

watch(
  () => props.image.url,
  (url) => loadImage(url),
  { immediate: true }
)

onMounted(() => {
  measure()
  window.addEventListener('resize', measure)
})
onBeforeUnmount(() => window.removeEventListener('resize', measure))

defineExpose({ measure })
</script>

<template>
  <div ref="container" class="scan-overlay" :aria-label="t('validation.photoLabel')" role="group">
    <p v-if="loadFailed" class="alert alert--error" role="alert">{{ t('validation.imageLoadFailed') }}</p>
    <v-stage v-else-if="width > 0" :config="{ width, height }">
      <v-layer>
        <v-image v-if="htmlImage" :config="{ image: htmlImage, width, height }" />
        <template v-for="poly in polygons" :key="poly.cell.id">
          <v-line :config="poly.line" @click="emit('select', poly.cell.id)" @tap="emit('select', poly.cell.id)" />
          <v-text :config="poly.glyph" />
        </template>
      </v-layer>
    </v-stage>
  </div>
</template>
