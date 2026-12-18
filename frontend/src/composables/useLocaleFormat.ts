/** Formatting bound to the current UI locale and club settings. */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Currency, LengthUnit } from '../api/types'
import {
  formatDate,
  formatDateTime,
  formatDecimal1,
  formatMoney,
  formatNumber,
  formatPercent,
  formatPeriod
} from '../lib/format'
import { formatHandicap } from '../lib/handicap'
import { convertLength } from '../lib/units'
import { useClubStore } from '../stores/club'

export function useLocaleFormat() {
  const { locale, t } = useI18n()
  const club = useClubStore()
  const lang = computed(() => String(locale.value))

  return {
    date: (iso: string | null | undefined) => formatDate(iso, lang.value),
    dateTime: (iso: string | null | undefined) => formatDateTime(iso, lang.value, club.timezone),
    number: (value: number | null | undefined, digits = 0) => formatNumber(value, lang.value, digits),
    decimal1: (value: number | null | undefined) => formatDecimal1(value, lang.value),
    percent: (ratio: number | null | undefined, digits = 1) => formatPercent(ratio, lang.value, digits),
    money: (minor: number, currency: Currency) => formatMoney(minor, currency, lang.value),
    handicap: (hi: number | null | undefined) => formatHandicap(hi, lang.value),
    period: (period: string) => formatPeriod(period, lang.value) ?? t('billing.trialPeriod'),
    length: (value: number, unit: LengthUnit) => {
      const target = club.units
      return `${formatNumber(convertLength(value, unit, target), lang.value)} ${t(`units.short.${target}`)}`
    }
  }
}
