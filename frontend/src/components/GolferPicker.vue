<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { golfersApi } from '../api/endpoints/golfers'
import type { GolferMatch, ScanPlayer } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { debounce } from '../lib/debounce'

const props = defineProps<{ player: ScanPlayer; disabled: boolean }>()
const emit = defineEmits<{ link: [golferId: string | null]; create: [name: string] }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const query = ref(props.player.name_text ?? '')
const results = ref<GolferMatch[]>([])
const searching = ref(false)
const searchFailed = ref(false)
const newName = ref(props.player.name_text ?? '')
const creating = ref(false)

async function search(): Promise<void> {
  const name = query.value.trim()
  if (name.length < 2) {
    results.value = []
    return
  }
  searching.value = true
  searchFailed.value = false
  try {
    results.value = await golfersApi.match(name, 5)
  } catch {
    searchFailed.value = true
  } finally {
    searching.value = false
  }
}

const debounced = debounce(() => {
  void search()
}, 300)
onBeforeUnmount(() => debounced.cancel())

function onQuery(event: Event): void {
  query.value = (event.target as HTMLInputElement).value
  debounced.call()
}

function submitCreate(): void {
  const name = newName.value.trim()
  if (name) {
    emit('create', name)
    creating.value = false
  }
}

const listId = `golfer-results-${props.player.position}`
</script>

<template>
  <div class="golfer-picker" data-test="golfer-picker">
    <div v-if="player.golfer" class="golfer-picker__linked">
      <strong>{{ player.golfer.display_name }}</strong>
      <span class="muted">
        {{ t('golfers.hi') }} {{ fmt.handicap(player.golfer.handicap_index) }}
        <template v-if="player.golfer.membership_number"> · #{{ player.golfer.membership_number }}</template>
      </span>
      <button type="button" class="btn btn--small" :disabled="disabled" data-test="unlink" @click="emit('link', null)">
        {{ t('validation.unlink') }}
      </button>
    </div>
    <p v-else class="golfer-picker__unlinked" role="status">{{ t('validation.notLinked') }}</p>

    <div v-if="player.golfer_candidates.length" class="golfer-picker__candidates">
      <span class="muted">{{ t('validation.suggestions') }}</span>
      <ul class="list-plain">
        <li v-for="c in player.golfer_candidates" :key="c.golfer_id">
          <button
            type="button"
            class="btn btn--small"
            :class="{ 'btn--primary': c.golfer_id === player.golfer_id }"
            :aria-pressed="c.golfer_id === player.golfer_id ? 'true' : 'false'"
            :disabled="disabled"
            data-test="candidate"
            @click="emit('link', c.golfer_id)"
          >
            {{ c.display_name }} <span class="muted">{{ fmt.percent(c.score, 0) }}</span>
          </button>
        </li>
      </ul>
    </div>

    <label class="field">
      <span>{{ t('validation.searchGolfer') }}</span>
      <input
        type="search"
        :value="query"
        :disabled="disabled"
        :aria-controls="listId"
        autocomplete="off"
        data-test="golfer-search"
        @input="onQuery"
      />
    </label>
    <p v-if="searching" class="muted" role="status">{{ t('common.loading') }}</p>
    <p v-if="searchFailed" class="alert alert--error" role="alert">{{ t('errors.network_error') }}</p>
    <ul :id="listId" class="list-plain">
      <li v-for="r in results" :key="r.golfer_id">
        <button type="button" class="btn btn--small" :disabled="disabled" data-test="result" @click="emit('link', r.golfer_id)">
          {{ r.display_name }}
          <span class="muted">
            {{ fmt.handicap(r.handicap_index) }}<template v-if="r.membership_number"> · #{{ r.membership_number }}</template>
            · {{ fmt.percent(r.score, 0) }}
          </span>
        </button>
      </li>
    </ul>

    <div class="golfer-picker__create">
      <button v-if="!creating" type="button" class="btn btn--small" :disabled="disabled" data-test="create-toggle" @click="creating = true">
        {{ t('validation.createGolfer') }}
      </button>
      <form v-else class="inline-form" @submit.prevent="submitCreate">
        <label class="field">
          <span>{{ t('golfers.displayName') }}</span>
          <input v-model="newName" type="text" required maxlength="120" data-test="create-name" />
        </label>
        <button type="submit" class="btn btn--primary btn--small" data-test="create-submit">{{ t('common.create') }}</button>
        <button type="button" class="btn btn--small" @click="creating = false">{{ t('common.cancel') }}</button>
      </form>
    </div>
  </div>
</template>
