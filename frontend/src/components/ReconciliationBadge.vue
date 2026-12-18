<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ScanPlayer } from '../api/types'
import { reconciliationState } from '../lib/reconciliation'

const props = defineProps<{ player: ScanPlayer; overrideReason: string }>()
const { t } = useI18n()

const state = computed(() => reconciliationState(props.player, props.overrideReason))
const GLYPH = { reconciled: '✓', overridden: '!', mismatch: '✕', not_applicable: '–' } as const
</script>

<template>
  <div class="recon" :class="`recon--${state}`" role="status" data-test="recon-badge">
    <span aria-hidden="true">{{ GLYPH[state] }}</span>
    {{ t(`reconciliation.state.${state}`) }}
    <ul v-if="player.reconciliation_issues.length" class="list-plain recon__issues">
      <li v-for="issue in player.reconciliation_issues" :key="issue">{{ t(`reconciliation.issue.${issue}`) }}</li>
    </ul>
  </div>
</template>
