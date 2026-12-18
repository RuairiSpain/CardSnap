<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import type { Box, FieldType } from '../api/types'
import BoxEditor from '../components/BoxEditor.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import GridRoleEditor from '../components/GridRoleEditor.vue'
import TemplateCanvas from '../components/TemplateCanvas.vue'
import { useAsync } from '../composables/useAsync'
import { useTemplateLabels } from '../composables/useTemplateLabels'
import { defaultNewBox, fieldKeyOptions } from '../lib/geometry'
import { useClubStore } from '../stores/club'
import { useCoursesStore } from '../stores/courses'
import { useTemplatesStore, type EditorTool } from '../stores/templates'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const club = useClubStore()
const courses = useCoursesStore()
const templates = useTemplatesStore()
const page = useAsync()
const action = useAsync()

const courseId = String(route.params.courseId)
const clubId = computed(() => club.currentClubId as string)
const templateId = computed(() => String(route.params.templateId))
const tees = computed(() => (courses.current?.tees ?? []).map((tee) => ({ id: tee.id, name: tee.name })))
const labels = useTemplateLabels(() => tees.value)
const template = computed(() => templates.template)
const roleEditor = ref<InstanceType<typeof GridRoleEditor> | null>(null)

const TOOLS: EditorTool[] = ['select', 'grid', 'field']
const FIELD_TYPES: FieldType[] = ['text', 'int', 'signature', 'date']
const fieldKeys = fieldKeyOptions()

const pendingBox = ref<Box | null>(null)
const newRows = ref(8)
const newCols = ref(13)
const newFieldType = ref<FieldType>('text')
const newFieldKey = ref('date')
const customSlug = ref('')
const discardOpen = ref(false)

const allErrors = computed(() => {
  const seen = new Set<string>()
  return [...templates.serverErrors, ...templates.localErrors].filter((e) => {
    const key = `${e.code}|${e.path}`
    if (seen.has(key)) {
      return false
    }
    seen.add(key)
    return true
  })
})

async function load(): Promise<void> {
  await page.run(async () => {
    if (courses.current?.id !== courseId) {
      await courses.loadOne(courseId)
    }
    await templates.loadList(courseId)
    await templates.open(templateId.value)
  })
}

function onCreate(box: Box): void {
  pendingBox.value = box
}

function slugify(value: string): string {
  return value
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

function confirmCreate(): void {
  const box = pendingBox.value as Box
  pendingBox.value = null
  if (templates.tool === 'grid') {
    templates.addGrid(box, Math.max(1, Number(newRows.value)), Math.max(1, Number(newCols.value)))
  } else {
    const key = newFieldKey.value === 'custom' ? `custom:${slugify(customSlug.value) || 'field'}` : newFieldKey.value
    templates.addField(box, newFieldType.value, key)
  }
}

function onFieldKey(event: Event): void {
  const field = templates.selectedField
  const value = (event.target as HTMLSelectElement).value
  if (field) {
    templates.updateField(field.id, { key: value })
  }
}

function onFieldType(event: Event): void {
  const field = templates.selectedField
  if (field) {
    templates.updateField(field.id, { type: (event.target as HTMLSelectElement).value as FieldType })
  }
}

function onMove(kind: 'grid' | 'field', id: string, box: Box): void {
  if (kind === 'grid') {
    templates.setGridBox(id, box)
  } else {
    templates.updateField(id, { box })
  }
}

/** Pointer-free creation: open the same dialog as after drawing, with a default box to adjust afterwards. */
function addWithoutDrawing(kind: 'grid' | 'field'): void {
  templates.setTool(kind)
  pendingBox.value = defaultNewBox(kind)
}

function onRoleFocus(gridId: string, list: 'lines' | 'positions', index: number): void {
  templates.select({ kind: 'grid', id: gridId })
  roleEditor.value?.focusRole(list, index)
}

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement
}

function onKeydown(event: KeyboardEvent): void {
  if (isTyping(event.target)) {
    return
  }
  const mod = event.ctrlKey || event.metaKey
  const key = event.key.toLowerCase()
  if (mod && key === 'z') {
    event.preventDefault()
    if (event.shiftKey) {
      templates.redo()
    } else {
      templates.undo()
    }
  } else if (mod && key === 'y') {
    event.preventDefault()
    templates.redo()
  } else if (key === 'delete' || key === 'backspace') {
    templates.removeSelected()
  }
}

async function goTo(id: string): Promise<void> {
  await router.push({ name: 'template-editor', params: { clubId: clubId.value, courseId, templateId: id } })
}

async function activate(): Promise<void> {
  await action.run(() => templates.activate(), { toast: true, success: 'template.activated' })
}

async function cloneDraft(): Promise<void> {
  const clone = await action.run(() => templates.cloneToDraft(), { toast: true })
  if (clone) {
    await goTo(clone.id)
  }
}

async function discard(): Promise<void> {
  discardOpen.value = false
  const ok = await action.run(async () => {
    await templates.discardDraft()
    return true
  }, { toast: true })
  if (ok) {
    await router.push({ name: 'course-editor', params: { clubId: clubId.value, courseId } })
  }
}

watch(templateId, (id) => page.run(() => templates.open(id)))
onMounted(() => {
  void load()
  window.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  void templates.flushSave()
})
</script>

<template>
  <section class="page page--wide template-editor">
    <header class="page__header">
      <RouterLink :to="{ name: 'course-editor', params: { clubId, courseId } }" class="btn btn--ghost">
        ← {{ courses.current?.name ?? t('nav.courses') }}
      </RouterLink>
      <h1>{{ t('template.title') }}</h1>
    </header>
    <ErrorBanner :error="page.error.value" />

    <template v-if="template">
      <div class="version-bar panel" role="toolbar" :aria-label="t('template.versionBar')">
        <label class="field field--inline">
          <span>{{ t('template.version') }}</span>
          <select :value="template.id" data-test="version-select" @change="goTo(($event.target as HTMLSelectElement).value)">
            <option v-for="v in templates.list" :key="v.id" :value="v.id">
              {{ t('template.versionN', { n: v.version }) }} · {{ t(`templateStatus.${v.status}`) }}
            </option>
          </select>
        </label>
        <button type="button" class="btn" :disabled="action.loading.value" data-test="clone" @click="cloneDraft">
          {{ t('template.clone') }}
        </button>
        <button
          v-if="templates.isDraft"
          type="button"
          class="btn btn--primary"
          :disabled="action.loading.value"
          data-test="activate"
          @click="activate"
        >
          {{ t('template.activate') }}
        </button>
        <button v-if="templates.isDraft" type="button" class="btn btn--danger" data-test="discard" @click="discardOpen = true">
          {{ t('template.discard') }}
        </button>
        <span class="muted" role="status" data-test="save-state">{{ t(`template.saveState.${templates.saveState}`) }}</span>
      </div>

      <p v-if="template.source === 'auto_layout' && templates.isDraft" class="alert alert--info" data-test="auto-banner">
        {{ t('template.autoLayoutBanner') }}
      </p>
      <p v-if="!templates.isDraft" class="alert alert--info" data-test="readonly-banner">{{ t('template.readOnly') }}</p>

      <div v-if="templates.isDraft" class="toolbar" role="toolbar" :aria-label="t('template.tools')">
        <button
          v-for="tool in TOOLS"
          :key="tool"
          type="button"
          class="btn btn--small"
          :class="{ 'btn--primary': templates.tool === tool }"
          :aria-pressed="templates.tool === tool ? 'true' : 'false'"
          :data-test="`tool-${tool}`"
          @click="templates.setTool(tool)"
        >
          {{ t(`template.tool.${tool}`) }}
        </button>
        <button type="button" class="btn btn--small" :disabled="!templates.canUndo" data-test="undo" @click="templates.undo()">
          {{ t('template.undo') }}
        </button>
        <button type="button" class="btn btn--small" :disabled="!templates.canRedo" data-test="redo" @click="templates.redo()">
          {{ t('template.redo') }}
        </button>
        <span class="muted">{{ t(`template.toolHint.${templates.tool}`) }}</span>
      </div>

      <div class="template-editor__layout">
        <TemplateCanvas
          :image-url="template.reference_image?.url ?? null"
          :image-width="template.reference_image?.width ?? 2000"
          :image-height="template.reference_image?.height ?? 1250"
          :definition="templates.definition"
          :selection="templates.selection"
          :tool="templates.tool"
          :disabled="!templates.isDraft"
          :tees="tees"
          @create="onCreate"
          @select="templates.select"
          @divider="templates.dragDivider"
          @move="onMove"
          @role-focus="onRoleFocus"
        />
        <aside class="template-editor__side">
          <BoxEditor
            :definition="templates.definition"
            :selection="templates.selection"
            :tees="tees"
            :disabled="!templates.isDraft"
            @select="templates.select"
            @box="onMove"
            @add="addWithoutDrawing"
          />
          <GridRoleEditor
            v-if="templates.selectedGrid"
            ref="roleEditor"
            :grid="templates.selectedGrid"
            :tees="tees"
            :disabled="!templates.isDraft"
            @role="(list, index, role) => templates.setRole((templates.selectedGrid as { id: string }).id, list, index, role)"
            @shape="(l, p) => templates.setShape((templates.selectedGrid as { id: string }).id, l, p)"
            @orientation="templates.flipOrientation((templates.selectedGrid as { id: string }).id)"
            @remove="templates.removeSelected()"
          />
          <section v-else-if="templates.selectedField" class="panel" data-test="field-editor">
            <h3>{{ t('template.fieldSettings') }}</h3>
            <label class="field">
              <span>{{ t('template.fieldType') }}</span>
              <select :value="templates.selectedField.type" :disabled="!templates.isDraft" @change="onFieldType">
                <option v-for="ft in FIELD_TYPES" :key="ft" :value="ft">{{ t(`template.fieldTypes.${ft}`) }}</option>
              </select>
            </label>
            <label class="field">
              <span>{{ t('template.fieldKey') }}</span>
              <select :value="templates.selectedField.key" :disabled="!templates.isDraft" data-test="field-key" @change="onFieldKey">
                <option v-for="k in fieldKeys" :key="k" :value="k">{{ labels.fieldLabel(k) }}</option>
                <option v-if="templates.selectedField.key.startsWith('custom:')" :value="templates.selectedField.key">
                  {{ labels.fieldLabel(templates.selectedField.key) }}
                </option>
              </select>
            </label>
            <button type="button" class="btn btn--danger btn--small" :disabled="!templates.isDraft" @click="templates.removeSelected()">
              {{ t('template.removeField') }}
            </button>
          </section>
          <p v-else class="muted">{{ t('template.selectHint') }}</p>

          <section v-if="allErrors.length" class="panel alert alert--error" role="alert" data-test="template-errors">
            <h3>{{ t('template.errorsTitle') }}</h3>
            <ul class="list-plain">
              <li v-for="(e, i) in allErrors" :key="i">{{ t(`template.errors.${e.code}`) }} <code>{{ e.path }}</code></li>
            </ul>
          </section>
          <ErrorBanner :error="templates.saveState === 'error' && templates.serverErrors.length === 0 ? templates.lastError : null" />
        </aside>
      </div>

      <ConfirmDialog
        :open="pendingBox !== null"
        :title="templates.tool === 'grid' ? t('template.newGrid') : t('template.newField')"
        :confirm-label="t('common.create')"
        @confirm="confirmCreate"
        @cancel="pendingBox = null"
      >
        <template v-if="templates.tool === 'grid'">
          <label class="field">
            <span>{{ t('template.rows') }}</span>
            <input v-model.number="newRows" type="number" min="1" max="40" data-test="new-rows" />
          </label>
          <label class="field">
            <span>{{ t('template.cols') }}</span>
            <input v-model.number="newCols" type="number" min="1" max="40" data-test="new-cols" />
          </label>
        </template>
        <template v-else>
          <label class="field">
            <span>{{ t('template.fieldType') }}</span>
            <select v-model="newFieldType" data-test="new-field-type">
              <option v-for="ft in FIELD_TYPES" :key="ft" :value="ft">{{ t(`template.fieldTypes.${ft}`) }}</option>
            </select>
          </label>
          <label class="field">
            <span>{{ t('template.fieldKey') }}</span>
            <select v-model="newFieldKey" data-test="new-field-key">
              <option v-for="k in fieldKeys" :key="k" :value="k">{{ labels.fieldLabel(k) }}</option>
              <option value="custom">{{ t('template.customField') }}</option>
            </select>
          </label>
          <label v-if="newFieldKey === 'custom'" class="field">
            <span>{{ t('template.customName') }}</span>
            <input v-model="customSlug" type="text" maxlength="40" data-test="custom-slug" />
          </label>
        </template>
      </ConfirmDialog>
      <ConfirmDialog
        :open="discardOpen"
        :title="t('template.discardTitle')"
        :message="t('template.discardBody')"
        danger
        @confirm="discard"
        @cancel="discardOpen = false"
      />
    </template>
  </section>
</template>
