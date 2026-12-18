<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ScanCell, ScanImage } from '../api/types'
import { cropView } from '../lib/geometry'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import BandIcon from './BandIcon.vue'

const props = defineProps<{ image: ScanImage | null; cell: ScanCell | null }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const view = computed(() =>
  props.image && props.cell?.polygon ? cropView(props.cell.polygon, props.image.width, props.image.height) : null
)

const style = computed(() => {
  const v = view.value
  if (!v || !props.image) {
    return {}
  }
  return {
    width: `${v.width}px`,
    height: `${v.height}px`,
    backgroundImage: `url("${props.image.url}")`,
    backgroundSize: `${v.backgroundWidth}px ${v.backgroundHeight}px`,
    backgroundPosition: `-${v.offsetX}px -${v.offsetY}px`
  }
})
</script>

<template>
  <section class="cell-zoom" aria-live="polite" data-test="cell-zoom">
    <template v-if="cell">
      <div v-if="view" class="cell-zoom__crop" role="img" :aria-label="t('validation.zoomLabel')" :style="style" />
      <p v-else class="muted">{{ t('validation.noCrop') }}</p>
      <dl class="cell-zoom__meta">
        <div>
          <dt>{{ t('validation.confidence') }}</dt>
          <dd><BandIcon :band="cell.band" /> {{ fmt.percent(cell.confidence, 0) }}</dd>
        </div>
        <div>
          <dt>{{ t('validation.ocrValue') }}</dt>
          <dd>{{ cell.ocr_value ?? '–' }}</dd>
        </div>
        <div>
          <dt>{{ t('validation.visionValue') }}</dt>
          <dd>{{ cell.vision_value ?? '–' }}</dd>
        </div>
        <div>
          <dt>{{ t('validation.originalValue') }}</dt>
          <dd>{{ cell.original_value || '–' }}</dd>
        </div>
      </dl>
    </template>
    <p v-else class="muted">{{ t('validation.selectCell') }}</p>
  </section>
</template>
