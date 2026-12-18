<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ScanStatus } from '../api/types'

defineProps<{ status: ScanStatus }>()
const { t } = useI18n()
</script>

<template>
  <span class="chip" :class="`chip--${status}`" data-test="status-chip">{{ t(`scanStatus.${status}`) }}</span>
</template>
