<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ConfidenceBand } from '../api/types'
import { BAND_GLYPH } from '../lib/bands'

defineProps<{ band: ConfidenceBand }>()
const { t } = useI18n()
</script>

<template>
  <span class="band-icon" :class="`band-icon--${band}`" role="img" :aria-label="t(`band.${band}`)" :title="t(`band.${band}`)">
    {{ BAND_GLYPH[band] }}
  </span>
</template>
