<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { Crumb } from '../lib/dashboard'

defineProps<{ crumbs: Crumb[] }>()
const { t } = useI18n()
</script>

<template>
  <nav class="breadcrumbs" :aria-label="t('platform.breadcrumbs')" data-test="breadcrumbs">
    <ol>
      <li v-for="crumb in crumbs" :key="crumb.level">
        <RouterLink v-if="crumb.to" :to="crumb.to">{{ crumb.labelKey ? t(crumb.labelKey) : crumb.label }}</RouterLink>
        <span v-else aria-current="page">{{ crumb.labelKey ? t(crumb.labelKey) : crumb.label }}</span>
      </li>
    </ol>
  </nav>
</template>
