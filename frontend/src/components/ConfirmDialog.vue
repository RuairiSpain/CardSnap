<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    message?: string
    confirmLabel?: string
    danger?: boolean
    requireText?: string
    busy?: boolean
  }>(),
  { message: '', confirmLabel: '', danger: false, requireText: '', busy: false }
)
const emit = defineEmits<{ confirm: []; cancel: [] }>()
const { t } = useI18n()
const typed = ref('')
const dialog = ref<HTMLElement | null>(null)

const canConfirm = computed(() => !props.busy && (!props.requireText || typed.value === props.requireText))

watch(
  () => props.open,
  async (open) => {
    typed.value = ''
    if (open) {
      await nextTick()
      dialog.value?.querySelector<HTMLElement>('input, select, textarea, button')?.focus()
    }
  }
)

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    emit('cancel')
  }
}
</script>

<template>
  <div v-if="open" class="modal-backdrop" @keydown="onKeydown">
    <div ref="dialog" class="modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title" data-test="confirm-dialog">
      <h2 id="confirm-title">{{ title }}</h2>
      <p v-if="message">{{ message }}</p>
      <slot />
      <label v-if="requireText" class="field">
        <span>{{ t('common.typeToConfirm', { text: requireText }) }}</span>
        <input v-model="typed" type="text" autocomplete="off" data-test="confirm-text" />
      </label>
      <div class="modal__actions">
        <button type="button" class="btn" data-test="confirm-cancel" @click="emit('cancel')">{{ t('common.cancel') }}</button>
        <button
          type="button"
          class="btn"
          :class="danger ? 'btn--danger' : 'btn--primary'"
          :disabled="!canConfirm"
          data-test="confirm-ok"
          @click="emit('confirm')"
        >
          {{ confirmLabel || t('common.confirm') }}
        </button>
      </div>
    </div>
  </div>
</template>
