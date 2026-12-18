<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { Scorecard } from '../api/types'
import { useLocaleFormat } from '../composables/useLocaleFormat'
import ScorecardGrid from './ScorecardGrid.vue'

/** Scorecard of one entry. Club staff get links to the scan overlay and the golfer profile; platform staff do not. */
withDefaults(defineProps<{ card: Scorecard; clubId?: string | null; readOnly?: boolean }>(), {
  clubId: null,
  readOnly: false
})
const { t } = useI18n()
const fmt = useLocaleFormat()
</script>

<template>
  <article class="scorecard-panel" data-test="scorecard-panel">
    <header class="page__header">
      <h2>{{ card.golfer.display_name }}</h2>
      <span v-if="card.golfer.membership_number" class="muted">#{{ card.golfer.membership_number }}</span>
      <span v-if="card.status !== 'ok'" class="badge badge--warn">{{ t(`playerStatus.${card.status}`) }}</span>
    </header>
    <dl class="stats" data-test="scorecard-stats">
      <div>
        <dt>{{ t('scorecard.handicapIndex') }}</dt>
        <dd>{{ fmt.handicap(card.handicap_index) }}</dd>
      </div>
      <div>
        <dt>{{ t('scorecard.courseHandicap') }}</dt>
        <dd>{{ card.course_handicap ?? '–' }}</dd>
      </div>
      <div>
        <dt>{{ t('scorecard.playingHandicap') }}</dt>
        <dd>{{ card.playing_handicap ?? '–' }} <span class="muted">({{ card.allowance_pct }}%)</span></dd>
      </div>
      <div>
        <dt>{{ t('scorecard.tee') }}</dt>
        <dd>
          <span v-if="card.tee.colour" class="swatch" :style="{ background: card.tee.colour }" aria-hidden="true" />
          {{ card.tee.name }}
          <span v-if="card.tee.course_rating !== null" class="muted">
            {{ t('scorecard.ratingSlope', { cr: fmt.decimal1(card.tee.course_rating), slope: card.tee.slope_rating }) }}
          </span>
        </dd>
      </div>
      <div>
        <dt>{{ t('leaderboard.scratch') }}</dt>
        <dd data-test="position-scratch">{{ card.positions.scratch ?? '–' }}</dd>
      </div>
      <div>
        <dt>{{ t('leaderboard.handicap') }}</dt>
        <dd data-test="position-handicap">{{ card.positions.handicap ?? '–' }}</dd>
      </div>
    </dl>
    <p class="muted">{{ card.course.name }} · {{ fmt.date(card.competition.played_on) }} · {{ card.competition.name }}</p>
    <ScorecardGrid :card="card" />
    <section class="scorecard-panel__links">
      <template v-if="card.image">
        <a :href="card.image.url" target="_blank" rel="noopener noreferrer" class="scorecard-panel__thumb" data-test="scorecard-image">
          <img :src="card.image.url" :alt="t('scorecard.imageAlt', { name: card.golfer.display_name })" loading="lazy" />
        </a>
        <RouterLink
          v-if="!readOnly && clubId"
          class="btn btn--small"
          :to="{ name: 'validation', params: { clubId, scanId: card.scan_id } }"
          data-test="scorecard-overlay"
        >
          {{ t('scorecard.openOverlay') }}
        </RouterLink>
      </template>
      <p v-else class="muted" data-test="scorecard-no-image">
        {{ card.image_deleted ? t('scorecard.imageDeleted') : t('scorecard.noImage') }}
      </p>
      <RouterLink
        v-if="!readOnly && clubId"
        class="btn btn--small"
        :to="{ name: 'golfer-detail', params: { clubId, golferId: card.golfer.id } }"
        data-test="scorecard-golfer"
      >
        {{ t('scorecard.golferProfile') }}
      </RouterLink>
    </section>
  </article>
</template>
