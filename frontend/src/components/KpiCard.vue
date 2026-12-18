<script setup lang="ts">
import type { Tone } from '../lib/dashboard'

withDefaults(defineProps<{ label: string; value: string; hint?: string; tone?: Tone }>(), { hint: '', tone: 'none' })
</script>

<template>
  <div class="kpi" :class="`kpi--${tone}`" data-test="kpi">
    <span class="kpi__label">{{ label }}</span>
    <strong class="kpi__value">{{ value }}</strong>
    <span v-if="hint" class="kpi__hint muted">{{ hint }}</span>
  </div>
</template>
