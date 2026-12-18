<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CellKind, ScanCell, ScanPlayer } from '../api/types'
import { useKeyboardGrid } from '../composables/useKeyboardGrid'
import type { GridPos } from '../lib/keyboardGrid'
import type { CellInputError } from '../lib/reconciliation'
import BandIcon from './BandIcon.vue'

const props = defineProps<{
  players: ScanPlayer[]
  cells: ScanCell[]
  holes: number[]
  values: Record<string, string>
  invalid: Record<string, CellInputError>
  focusedCellId: string | null
  editable: boolean
}>()
const emit = defineEmits<{
  focus: [cellId: string]
  input: [cellId: string, value: string]
  commit: [cellId: string]
  restore: [cellId: string]
}>()
const { t } = useI18n()

const TOTALS: Record<'score' | 'points', CellKind[]> = {
  score: ['out', 'in', 'total'],
  points: ['points_out', 'points_in', 'points_total']
}

interface GridRow {
  key: string
  player: ScanPlayer
  kind: 'score' | 'points'
}

const cellIndex = computed(() => {
  const map = new Map<string, ScanCell>()
  for (const cell of props.cells) {
    const key = cell.hole_number !== null ? `${cell.player_position}:${cell.kind}:${cell.hole_number}` : `${cell.player_position}:${cell.kind}`
    map.set(key, cell)
  }
  return map
})

const rows = computed<GridRow[]>(() => {
  const out: GridRow[] = []
  for (const player of props.players) {
    for (const kind of ['score', 'points'] as const) {
      if (props.cells.some((c) => c.player_position === player.position && c.kind === kind)) {
        out.push({ key: `${player.position}-${kind}`, player, kind })
      }
    }
  }
  return out
})

const columnCount = computed(() => props.holes.length + 3)
const par = computed(() => {
  const holes = props.players[0]?.holes ?? []
  return new Map(holes.map((h) => [h.hole, h.par]))
})

/** rows × columns matrix of cells (null where the card has no such cell). */
const matrix = computed<(ScanCell | null)[][]>(() =>
  rows.value.map((row) => {
    const holeCells = props.holes.map(
      (hole) => cellIndex.value.get(`${row.player.position}:${row.kind}:${hole}`) ?? null
    )
    const totalCells = TOTALS[row.kind].map((kind) => cellIndex.value.get(`${row.player.position}:${kind}`) ?? null)
    return [...holeCells, ...totalCells]
  })
)

function cellAt(pos: GridPos): ScanCell | null {
  return matrix.value[pos.row]?.[pos.col] ?? null
}

const positions = computed(() => {
  const map = new Map<string, GridPos>()
  matrix.value.forEach((cells, row) =>
    cells.forEach((cell, col) => {
      if (cell) {
        map.set(cell.id, { row, col })
      }
    })
  )
  return map
})

const inputs: Record<string, HTMLInputElement> = {}

function setInput(cellId: string, el: unknown): void {
  if (el instanceof HTMLInputElement) {
    inputs[cellId] = el
  }
}

function focusCell(cellId: string): void {
  const el = inputs[cellId]
  if (el && document.activeElement !== el) {
    el.focus()
    el.select()
  }
}

const keyboard = useKeyboardGrid({
  rows: computed(() => rows.value.length),
  cols: columnCount,
  isNavigable: (pos) => cellAt(pos) !== null,
  onMove: (pos) => emit('focus', (cellAt(pos) as ScanCell).id),
  onEscape: (pos) => emit('restore', (cellAt(pos) as ScanCell).id)
})

function onKeydown(event: KeyboardEvent, cell: ScanCell): void {
  keyboard.onKeydown(event, positions.value.get(cell.id) as GridPos)
}

function valueOf(cell: ScanCell): string {
  return props.values[cell.id] ?? cell.value
}

function playerName(player: ScanPlayer): string {
  return player.golfer?.display_name ?? player.name_text ?? t('validation.playerN', { n: player.position })
}

function label(row: GridRow, col: number): string {
  const what =
    col < props.holes.length
      ? t('validation.holeN', { n: props.holes[col] })
      : t(`cellKind.${TOTALS[row.kind][col - props.holes.length]}`)
  return t('validation.cellLabel', { player: playerName(row.player), what, kind: t(`cellKind.${row.kind}`) })
}

watch(
  () => props.focusedCellId,
  async (id) => {
    if (id) {
      await nextTick()
      focusCell(id)
    }
  }
)
</script>

<template>
  <div class="score-grid-wrap">
    <table class="score-grid" data-test="score-grid">
      <caption class="visually-hidden">{{ t('validation.gridCaption') }}</caption>
      <thead>
        <tr>
          <th scope="col">{{ t('validation.player') }}</th>
          <th v-for="hole in holes" :key="hole" scope="col">{{ hole }}</th>
          <th scope="col">{{ t('cellKind.out') }}</th>
          <th scope="col">{{ t('cellKind.in') }}</th>
          <th scope="col">{{ t('cellKind.total') }}</th>
        </tr>
        <tr class="score-grid__par">
          <th scope="row">{{ t('courses.par') }}</th>
          <td v-for="hole in holes" :key="hole">{{ par.get(hole) ?? '' }}</td>
          <td colspan="3" />
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, r) in rows" :key="row.key">
          <th scope="row">
            {{ playerName(row.player) }}
            <span class="muted"> · {{ t(`cellKind.${row.kind}`) }}</span>
          </th>
          <td v-for="(cell, c) in matrix[r]" :key="c" :class="{ 'score-grid__total': c >= holes.length }">
            <span
              v-if="cell"
              class="score-grid__cell"
              :class="[`band-${cell.band}`, { 'is-focused': cell.id === focusedCellId }]"
            >
              <input
                :ref="(el) => setInput(cell.id, el)"
                type="text"
                inputmode="numeric"
                autocomplete="off"
                maxlength="3"
                class="score-grid__input"
                :value="valueOf(cell)"
                :readonly="!editable"
                :aria-label="label(row, c)"
                :aria-invalid="invalid[cell.id] ? 'true' : 'false'"
                :data-cell-id="cell.id"
                @focus="emit('focus', cell.id)"
                @input="emit('input', cell.id, ($event.target as HTMLInputElement).value)"
                @blur="emit('commit', cell.id)"
                @keydown="onKeydown($event, cell)"
              />
              <BandIcon v-if="!cell.corrected" :band="cell.band" />
            </span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
