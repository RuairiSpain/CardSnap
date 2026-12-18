import { api } from '../client'
import type {
  DateRange,
  ItemsResponse,
  Page,
  WebhookCreated,
  WebhookDelivery,
  WebhookEndpoint,
  WebhookEventType
} from '../types'

export const exportsApi = {
  roundsCsv: (range: DateRange) =>
    api.get<Blob>('/exports/rounds.csv', {
      query: { from: range.from, to: range.to },
      responseType: 'blob',
      headers: { Accept: 'text/csv' }
    })
}

export const webhooksApi = {
  list: async (): Promise<WebhookEndpoint[]> =>
    (await api.get<ItemsResponse<WebhookEndpoint>>('/webhooks')).items,
  create: (url: string, events: WebhookEventType[]) => api.post<WebhookCreated>('/webhooks', { url, events }),
  update: (id: string, body: { url?: string; events?: WebhookEventType[]; active?: boolean }) =>
    api.patch<WebhookEndpoint>(`/webhooks/${id}`, body),
  remove: (id: string) => api.del(`/webhooks/${id}`),
  rotateSecret: (id: string) => api.post<{ secret: string }>(`/webhooks/${id}/rotate-secret`),
  test: (id: string) => api.post<{ delivery_id: string }>(`/webhooks/${id}/test`),
  deliveries: (id: string, params: { limit?: number; cursor?: string } = {}) =>
    api.get<Page<WebhookDelivery>>(`/webhooks/${id}/deliveries`, { query: params })
}
