import { api } from '../client'
import type {
  AdminFeedbackFilters,
  AdminFeedbackItem,
  AdminFeedbackPatch,
  FeedbackCreate,
  FeedbackItem,
  FeedbackList,
  Page
} from '../types'

const platform = { tenant: false }

/** Club side (X-Club-Id) — API §16.1-16.2. */
export const feedbackApi = {
  create: (body: FeedbackCreate) => api.post<FeedbackItem>('/feedback', body),
  list: (params: { limit?: number; cursor?: string } = {}) => api.get<FeedbackList>('/feedback', { query: params })
}

/** Platform inbox — API §16.3-16.4. */
export const adminFeedbackApi = {
  list: (filters: AdminFeedbackFilters = {}) =>
    api.get<Page<AdminFeedbackItem>>('/admin/feedback', { ...platform, query: { ...filters } }),
  update: (id: string, body: AdminFeedbackPatch) =>
    api.patch<AdminFeedbackItem>(`/admin/feedback/${id}`, body, platform)
}
