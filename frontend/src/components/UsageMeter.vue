<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { UsageSummary } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { usageLevel, usagePercent } from '../lib/plans'

const props = defineProps<{ usage: UsageSummary }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const percent = computed(() => usagePercent(props.usage))
const level = computed(() => usageLevel(props.usage))
const periodLabel = computed(() => (props.usage.period === 'trial' ? t('usage.trialTotal') : fmt.period(props.usage.period)))
</script>

<template>
  <section class="usage-meter" :class="`usage-meter--${level}`" data-test="usage-meter">
    <h3 class="usage-meter__title">{{ t('usage.title') }} · {{ periodLabel }}</h3>
    <div
      class="usage-meter__bar"
      role="progressbar"
      :aria-valuenow="percent"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-label="t('usage.title')"
    >
      <div class="usage-meter__fill" :style="{ width: `${percent}%` }" />
    </div>
    <p>
      {{ t('usage.used', { used: fmt.number(usage.used_cards), included: fmt.number(usage.included_cards) }) }}
    </p>
    <p v-if="usage.overage_cards > 0" data-test="overage">
      {{ t('usage.overage', usage.overage_cards, { named: { n: fmt.number(usage.overage_cards) } }) }}
      <template v-if="usage.overage_unit_amount !== null && usage.currency">
        · {{ t('usage.overagePrice', { price: fmt.money(usage.overage_unit_amount, usage.currency) }) }}
      </template>
    </p>
    <p v-else class="muted">{{ t('usage.remaining', { n: fmt.number(usage.remaining_included) }) }}</p>
    <p v-if="usage.cap_cards !== null" class="muted">{{ t('usage.cap', { n: fmt.number(usage.cap_cards) }) }}</p>
  </section>
</template>
