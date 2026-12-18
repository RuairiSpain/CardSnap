import { api } from '../client'
import type { Course, CourseCreate, CourseHole, ItemsResponse, Tee, TeeWrite } from '../types'

export const coursesApi = {
  list: async (includeArchived = false): Promise<Course[]> =>
    (await api.get<ItemsResponse<Course>>('/courses', { query: { include_archived: includeArchived } })).items,
  create: (body: CourseCreate) => api.post<Course>('/courses', body),
  get: (courseId: string) => api.get<Course>(`/courses/${courseId}`),
  update: (courseId: string, body: { name?: string; archived?: boolean }) =>
    api.patch<Course>(`/courses/${courseId}`, body),
  putHoles: (courseId: string, holes: CourseHole[]) => api.put<Course>(`/courses/${courseId}/holes`, { holes }),
  createTee: (courseId: string, body: TeeWrite) => api.post<Tee>(`/courses/${courseId}/tees`, body),
  updateTee: (courseId: string, teeId: string, body: Partial<TeeWrite>) =>
    api.patch<Tee>(`/courses/${courseId}/tees/${teeId}`, body),
  deleteTee: (courseId: string, teeId: string) => api.del(`/courses/${courseId}/tees/${teeId}`)
}
