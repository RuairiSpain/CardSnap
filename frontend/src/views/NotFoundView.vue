<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <section class="page page--narrow">
    <h1>{{ t('notFound.title') }}</h1>
    <p>{{ t('notFound.body') }}</p>
    <RouterLink class="btn btn--primary" :to="{ name: 'home' }">{{ t('notFound.home') }}</RouterLink>
  </section>
</template>
