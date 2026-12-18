<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Leaderboard, LeaderboardRow } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { countbackEntries, formatScore, primaryColumn } from '../lib/leaderboard'
import { formatToPar, thruLabel } from '../lib/scorecard'

const props = withDefaults(
  defineProps<{ leaderboard: Leaderboard; divisions?: Record<string, string>; selectable?: boolean }>(),
  { divisions: () => ({}), selectable: false }
)
const emit = defineEmits<{ select: [LeaderboardRow] }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const column = computed(() => primaryColumn(props.leaderboard.format, props.leaderboard.scoring_basis))
const showDivision = computed(() => Object.keys(props.divisions).length > 0 && props.leaderboard.division_id === null)
const showToPar = computed(() => props.leaderboard.format === 'stroke' && props.leaderboard.rows.some((r) => r.to_par !== undefined))
const showThru = computed(() => props.leaderboard.rows.some((r) => r.in_progress !== undefined))
</script>

<template>
  <div class="table-wrap">
    <table class="table leaderboard" data-test="leaderboard">
      <caption class="visually-hidden">{{ t('competitions.leaderboard') }}</caption>
      <thead>
        <tr>
          <th scope="col">{{ t('competitions.position') }}</th>
          <th scope="col">{{ t('common.name') }}</th>
          <th v-if="showDivision" scope="col">{{ t('competitions.division') }}</th>
          <th scope="col">{{ t('golfers.hi') }}</th>
          <th scope="col">{{ t('competitions.playingHandicap') }}</th>
          <th scope="col">{{ t('competitions.gross') }}</th>
          <th scope="col">{{ t('competitions.net') }}</th>
          <th v-if="column === 'points'" scope="col">{{ t('competitions.points') }}</th>
          <th v-if="column === 'par_bogey'" scope="col">{{ t('competitions.parBogey') }}</th>
          <th v-if="showToPar" scope="col">{{ t('leaderboard.toPar') }}</th>
          <th v-if="showThru" scope="col">{{ t('leaderboard.thru') }}</th>
          <th scope="col">{{ t('competitions.countback') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="leaderboard.rows.length === 0">
          <td colspan="12" class="muted">{{ t('competitions.noEntries') }}</td>
        </tr>
        <tr
          v-for="row in leaderboard.rows"
          :key="row.round_id"
          :class="{ 'is-unranked': row.position === null, 'is-live': row.in_progress }"
        >
          <th scope="row">{{ row.position_label }}</th>
          <td>
            <button
              v-if="selectable"
              type="button"
              class="btn btn--ghost btn--small leaderboard__name"
              :data-test="`row-${row.round_id}`"
              :aria-label="t('leaderboard.openScorecard', { name: row.display_name })"
              @click="emit('select', row)"
            >
              {{ row.display_name }}
            </button>
            <template v-else>{{ row.display_name }}</template>
            <span v-if="row.membership_number" class="muted">#{{ row.membership_number }}</span>
          </td>
          <td v-if="showDivision">{{ row.division_id ? divisions[row.division_id] ?? '' : '' }}</td>
          <td>{{ fmt.handicap(row.handicap_index) }}</td>
          <td>{{ row.playing_handicap ?? '–' }}</td>
          <td :class="{ 'is-primary': column === 'gross' }">{{ formatScore(row.gross, 'gross') }}</td>
          <td :class="{ 'is-primary': column === 'net' }">{{ formatScore(row.net, 'net') }}</td>
          <td v-if="column === 'points'" class="is-primary">{{ formatScore(row.points, 'points') }}</td>
          <td v-if="column === 'par_bogey'" class="is-primary">{{ formatScore(row.par_bogey, 'par_bogey') }}</td>
          <td v-if="showToPar">{{ formatToPar(row.to_par) }}</td>
          <td v-if="showThru" :data-test="`thru-${row.round_id}`">{{ thruLabel({ in_progress: !!row.in_progress, thru: row.thru ?? null, status: row.status, position: row.position }) }}</td>
          <td class="countback">
            <span v-for="entry in countbackEntries(row.countback)" :key="entry.key" class="countback__item">
              {{ t(`competitions.cb.${entry.key}`) }} {{ entry.value }}
            </span>
            <span v-if="row.countback_decided" class="badge badge--info" :title="t('competitions.countbackDecidedHint')">
              {{ t('competitions.countbackDecided') }}
            </span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
