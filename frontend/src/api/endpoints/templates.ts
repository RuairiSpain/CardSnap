import { api } from '../client'
import type { ItemsResponse, Template, TemplateDefinition, TemplateSummary } from '../types'

export const templatesApi = {
  list: async (courseId: string): Promise<TemplateSummary[]> =>
    (await api.get<ItemsResponse<TemplateSummary>>(`/courses/${courseId}/templates`)).items,
  create: (courseId: string, uploadId: string, definition: TemplateDefinition | null = null) =>
    api.post<Template>(`/courses/${courseId}/templates`, { upload_id: uploadId, definition }),
  autoLayout: (courseId: string, uploadId: string) =>
    api.post<Template>(`/courses/${courseId}/templates/auto-layout`, { upload_id: uploadId }),
  get: (templateId: string) => api.get<Template>(`/templates/${templateId}`),
  save: (templateId: string, definition: TemplateDefinition) =>
    api.put<Template>(`/templates/${templateId}`, { definition }),
  activate: (templateId: string) => api.post<Template>(`/templates/${templateId}/activate`),
  clone: (templateId: string) => api.post<Template>(`/templates/${templateId}/clone`),
  remove: (templateId: string) => api.del(`/templates/${templateId}`)
}
