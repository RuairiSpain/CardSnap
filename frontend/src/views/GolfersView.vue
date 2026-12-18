<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { GolferGender, GolferImportResult } from '../api/types'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAsync } from '../composables/useAsync'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { MAX_IMPORT_BYTES, previewGolferImport, type ImportPreview } from '../lib/csv'
import { debounce } from '../lib/debounce'
import { parseHandicap } from '../lib/handicap'
import { useClubStore } from '../stores/club'
import { useGolfersStore } from '../stores/golfers'
import { useUiStore } from '../stores/ui'

const { t } = useI18n()
const club = useClubStore()
const golfers = useGolfersStore()
const ui = useUiStore()
const fmt = useLocaleFormat()
const list = useAsync()
const create = useAsync()
const importer = useAsync()

const clubId = computed(() => club.currentClubId as string)
const isAdmin = computed(() => club.hasRole('admin'))
const showCreate = ref(false)
const form = ref({ display_name: '', membership_number: '', handicap: '', gender: 'unspecified' as GolferGender, email: '' })
const importFile = ref<File | null>(null)
const preview = ref<ImportPreview | null>(null)
const importResult = ref<GolferImportResult | null>(null)

const search = (): Promise<unknown> => list.run(() => golfers.search())
const debouncedSearch = debounce(() => void search(), 300)
onBeforeUnmount(() => debouncedSearch.cancel())

async function submitCreate(): Promise<void> {
  const raw = form.value.handicap.trim()
  const hi = raw ? parseHandicap(raw) : null
  if (raw && hi === null) {
    ui.notify('golfers.invalidHandicap', 'error')
    return
  }
  const created = await create.run(() =>
    golfers.create({
      display_name: form.value.display_name.trim(),
      membership_number: form.value.membership_number.trim() || null,
      handicap_index: hi,
      gender: form.value.gender,
      email: form.value.email.trim() || null
    })
  )
  if (created) {
    form.value = { display_name: '', membership_number: '', handicap: '', gender: 'unspecified', email: '' }
    showCreate.value = false
    ui.notify('golfers.created', 'success')
  }
}

async function onImportFile(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0] ?? null
  importFile.value = file
  importResult.value = null
  preview.value = file && file.size <= MAX_IMPORT_BYTES ? previewGolferImport(await file.text()) : null
}

async function runImport(): Promise<void> {
  const file = importFile.value as File
  const result = await importer.run(() => golfers.importCsv(file))
  if (result) {
    importResult.value = result
    await search()
  }
}

onMounted(search)
</script>

<template>
  <section class="page">
    <header class="page__header">
      <h1>{{ t('nav.golfers') }}</h1>
      <button type="button" class="btn btn--primary" data-test="toggle-create" @click="showCreate = !showCreate">
        {{ t('golfers.create') }}
      </button>
    </header>

    <form v-if="showCreate" class="panel form-grid" data-test="golfer-create" @submit.prevent="submitCreate">
      <ErrorBanner :error="create.error.value" />
      <label class="field">
        <span>{{ t('golfers.displayName') }}</span>
        <input v-model="form.display_name" type="text" required maxlength="120" data-test="new-name" />
      </label>
      <label class="field">
        <span>{{ t('golfers.membershipNumber') }}</span>
        <input v-model="form.membership_number" type="text" maxlength="40" />
      </label>
      <label class="field">
        <span>{{ t('golfers.hi') }}</span>
        <input v-model="form.handicap" type="text" inputmode="decimal" :placeholder="t('golfers.hiPlaceholder')" data-test="new-hi" />
      </label>
      <label class="field">
        <span>{{ t('golfers.gender') }}</span>
        <select v-model="form.gender">
          <option value="male">{{ t('gender.male') }}</option>
          <option value="female">{{ t('gender.female') }}</option>
          <option value="unspecified">{{ t('gender.unspecified') }}</option>
        </select>
      </label>
      <label class="field">
        <span>{{ t('common.email') }} ({{ t('common.optional') }})</span>
        <input v-model="form.email" type="email" />
      </label>
      <div class="form-actions">
        <button type="submit" class="btn btn--primary" :disabled="create.loading.value || !form.display_name.trim()" data-test="new-submit">
          {{ t('common.create') }}
        </button>
      </div>
    </form>

    <form class="panel inline-form" role="search" @submit.prevent="search">
      <label class="field">
        <span>{{ t('common.search') }}</span>
        <input v-model="golfers.query" type="search" data-test="golfer-q" @input="debouncedSearch.call()" />
      </label>
      <label class="check">
        <input v-model="golfers.activeOnly" type="checkbox" data-test="active-only" @change="search" />
        {{ t('golfers.activeOnly') }}
      </label>
    </form>

    <ErrorBanner :error="list.error.value" />
    <p v-if="list.loading.value" class="muted" role="status">{{ t('common.loading') }}</p>
    <p v-if="!list.loading.value && golfers.items.length === 0" class="empty-state">{{ t('golfers.empty') }}</p>
    <div v-if="golfers.items.length" class="table-wrap">
      <table class="table" data-test="golfers-table">
        <thead>
          <tr>
            <th scope="col">{{ t('common.name') }}</th>
            <th scope="col">{{ t('golfers.membershipNumber') }}</th>
            <th scope="col">{{ t('golfers.hi') }}</th>
            <th scope="col">{{ t('golfers.gender') }}</th>
            <th scope="col">{{ t('common.status') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="g in golfers.items" :key="g.id">
            <td>
              <RouterLink :to="{ name: 'golfer-detail', params: { clubId, golferId: g.id } }">{{ g.display_name }}</RouterLink>
            </td>
            <td>{{ g.membership_number ?? '–' }}</td>
            <td>{{ fmt.handicap(g.handicap_index) }}</td>
            <td>{{ g.gender ? t(`gender.${g.gender}`) : '–' }}</td>
            <td>{{ g.erased ? t('golfers.erased') : g.active ? t('golfers.active') : t('golfers.inactive') }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="golfers.nextCursor" type="button" class="btn" data-test="load-more" @click="list.run(() => golfers.loadMore())">
      {{ t('common.loadMore') }}
    </button>

    <section v-if="isAdmin" class="panel" data-test="import">
      <h2>{{ t('golfers.importTitle') }}</h2>
      <p class="muted">{{ t('golfers.importHint') }}</p>
      <label class="field">
        <span>{{ t('golfers.importFile') }}</span>
        <input type="file" accept=".csv,text/csv" data-test="import-file" @change="onImportFile" />
      </label>
      <p v-if="importFile && !preview" class="alert alert--error" role="alert">{{ t('golfers.importTooLarge') }}</p>
      <template v-if="preview">
        <p data-test="import-preview">{{ t('golfers.importRows', preview.rowCount) }}</p>
        <p v-if="preview.missing.length" class="alert alert--error" role="alert">
          {{ t('golfers.importMissing', { columns: preview.missing.join(', ') }) }}
        </p>
        <p v-if="preview.unknown.length" class="alert alert--warn">
          {{ t('golfers.importUnknown', { columns: preview.unknown.join(', ') }) }}
        </p>
        <button
          type="button"
          class="btn btn--primary"
          :disabled="!preview.headerOk || importer.loading.value"
          data-test="import-run"
          @click="runImport"
        >
          {{ t('golfers.importRun') }}
        </button>
      </template>
      <ErrorBanner :error="importer.error.value" />
      <div v-if="importResult" data-test="import-result" role="status">
        <p>{{ t('golfers.importResult', { created: importResult.created, updated: importResult.updated }) }}</p>
        <ul v-if="importResult.errors.length" class="list-plain alert alert--warn">
          <li v-for="e in importResult.errors" :key="e.line">
            {{ t('golfers.importLineError', { line: e.line, error: t(`golfers.importErrors.${e.code}`) }) }}
          </li>
        </ul>
      </div>
    </section>
  </section>
</template>
