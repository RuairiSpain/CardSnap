<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RANGE_PRESETS, type DateRange, type RangePreset } from '../lib/dashboard'

const props = defineProps<{ preset: RangePreset | 'custom'; range: DateRange }>()
const emit = defineEmits<{ preset: [RangePreset]; custom: [DateRange] }>()
const { t } = useI18n()
const from = ref(props.range.from)
const to = ref(props.range.to)
watch(
  () => props.range,
  (r) => {
    from.value = r.from
    to.value = r.to
  }
)
</script>

<template>
  <div class="toolbar date-range" role="group" :aria-label="t('platform.dateRange')" data-test="date-range">
    <div class="chips">
      <button
        v-for="p in RANGE_PRESETS"
        :key="p"
        type="button"
        class="chip chip--toggle"
        :aria-pressed="preset === p ? 'true' : 'false'"
        :data-test="`preset-${p}`"
        @click="emit('preset', p)"
      >
        {{ t(`platform.presets.${p}`) }}
      </button>
    </div>
    <label class="field field--inline">
      <span>{{ t('common.from') }}</span>
      <input v-model="from" type="date" data-test="range-from" />
    </label>
    <label class="field field--inline">
      <span>{{ t('common.to') }}</span>
      <input v-model="to" type="date" data-test="range-to" />
    </label>
    <button type="button" class="btn btn--small" data-test="range-apply" @click="emit('custom', { from, to })">
      {{ t('platform.apply') }}
    </button>
  </div>
</template>
