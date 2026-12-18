/** Localized labels for template line roles, position roles and field keys (API §8.1). */
import { useI18n } from 'vue-i18n'
import { parseRole } from '../lib/geometry'

export interface TeeOption {
  id: string
  name: string
}

const PLAIN_LINES = ['hole', 'par', 'si', 'ignore']
const PLAIN_POSITIONS = ['out', 'in', 'total', 'label', 'hcp', 'net', 'blank']
const PLAIN_FIELDS = ['date', 'competition_name', 'marker_name', 'marker_signature']

export function useTemplateLabels(tees: () => TeeOption[] = () => []) {
  const { t } = useI18n()

  function lineLabel(role: string): string {
    const { base, arg } = parseRole(role)
    if (PLAIN_LINES.includes(role)) {
      return t(`template.roles.${role}`)
    }
    if (base === 'yards') {
      if (arg === 'unassigned') {
        return t('template.roles.yardsUnassigned')
      }
      const tee = tees().find((x) => x.id === arg)
      return t('template.roles.yards', { tee: tee ? tee.name : t('template.unknownTee') })
    }
    return t(`template.roles.${base}`, { n: arg ?? '' })
  }

  function positionLabel(role: string): string {
    if (PLAIN_POSITIONS.includes(role)) {
      return t(`template.positions.${role}`)
    }
    return t('template.positions.h', { n: role.slice(1) })
  }

  function fieldLabel(key: string): string {
    const { base, arg } = parseRole(key)
    if (PLAIN_FIELDS.includes(key)) {
      return t(`template.fieldKeys.${key}`)
    }
    return t(`template.fieldKeys.${base}`, { n: arg ?? '' })
  }

  return { lineLabel, positionLabel, fieldLabel }
}
