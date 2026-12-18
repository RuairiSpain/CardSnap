<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Division, Leaderboard, LeaderboardRow, LeaderboardType } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import { LEADERBOARD_TYPES } from '../lib/leaderboard'
import LeaderboardTable from './LeaderboardTable.vue'

/** Scratch | Handicap tabs, division chips and the selectable leaderboard (SPEC §3.14). */
const props = withDefaults(
  defineProps<{
    leaderboard: Leaderboard | null
    divisions: Division[]
    type: LeaderboardType | null
    divisionId: string | null
    selectable?: boolean
  }>(),
  { selectable: true }
)
const emit = defineEmits<{ change: [{ type: LeaderboardType; divisionId: string | null }]; select: [LeaderboardRow] }>()
const { t } = useI18n()
const fmt = useLocaleFormat()

const current = computed<LeaderboardType>(() => props.type ?? props.leaderboard?.type ?? 'handicap')
const divisionNames = computed(() => Object.fromEntries(props.divisions.filter((d) => d.id).map((d) => [d.id as string, d.name])))

function pick(type: LeaderboardType, divisionId: string | null): void {
  emit('change', { type, divisionId })
}
</script>

<template>
  <section class="leaderboard-panel" data-test="leaderboard-panel">
    <div class="tabs" role="tablist" :aria-label="t('leaderboard.boardType')">
      <button
        v-for="kind in LEADERBOARD_TYPES"
        :key="kind"
        type="button"
        role="tab"
        class="tab"
        :aria-selected="current === kind"
        :data-test="`board-${kind}`"
        @click="pick(kind, divisionId)"
      >
        {{ t(`leaderboard.${kind}`) }}
      </button>
    </div>
    <p class="muted small">{{ t(`leaderboard.${current}Hint`) }}</p>
    <div v-if="divisions.length" class="chips" role="group" :aria-label="t('competitions.divisions')">
      <button
        type="button"
        class="chip chip--toggle"
        :aria-pressed="divisionId === null ? 'true' : 'false'"
        data-test="division-all"
        @click="pick(current, null)"
      >
        {{ t('competitions.overall') }}
      </button>
      <button
        v-for="d in divisions"
        :key="d.id"
        type="button"
        class="chip chip--toggle"
        :aria-pressed="divisionId === d.id ? 'true' : 'false'"
        :data-test="`division-${d.id}`"
        @click="pick(current, d.id ?? null)"
      >
        {{ d.name }}
      </button>
    </div>
    <LeaderboardTable
      v-if="leaderboard"
      :leaderboard="leaderboard"
      :divisions="divisionNames"
      :selectable="selectable"
      @select="(row) => emit('select', row)"
    />
    <p v-if="leaderboard" class="muted">
      {{ t('competitions.generatedAt', { time: fmt.dateTime(leaderboard.generated_at) }) }}
    </p>
  </section>
</template>
