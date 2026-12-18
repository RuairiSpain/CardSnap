import { api } from '../client'
import type { Accuracy, AuditEntry, AuditFilters, DateRange, Page } from '../types'

export const analyticsApi = {
  accuracy: (range: DateRange = {}) =>
    api.get<Accuracy>('/analytics/accuracy', { query: { from: range.from, to: range.to } }),
  auditLog: (filters: AuditFilters = {}) => api.get<Page<AuditEntry>>('/audit-log', { query: { ...filters } })
}
