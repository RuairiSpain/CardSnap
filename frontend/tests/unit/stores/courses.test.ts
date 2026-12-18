import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { coursesApi } from '@/api/endpoints/courses'
import { useCoursesStore } from '@/stores/courses'
import { makeCourse, makeTee } from '../../fixtures'

beforeEach(() => setActivePinia(createPinia()))

describe('courses store', () => {
  it('loads once and reuses the list', async () => {
    const list = vi.spyOn(coursesApi, 'list').mockResolvedValue([makeCourse()])
    const courses = useCoursesStore()
    await courses.ensureLoaded()
    await courses.ensureLoaded()
    expect(list).toHaveBeenCalledTimes(1)
    expect(courses.byId('course-1')?.name).toBe('Championship')
    expect(courses.byId(null)).toBeUndefined()
  })

  it('resets loading on failure', async () => {
    vi.spyOn(coursesApi, 'list').mockRejectedValue(new Error('x'))
    const courses = useCoursesStore()
    await expect(courses.load(true)).rejects.toThrow('x')
    expect(courses.loading).toBe(false)
  })

  it('creates and updates courses, keeping the list sorted and current in sync', async () => {
    const courses = useCoursesStore()
    courses.courses = [makeCourse({ id: 'b', name: 'B' })]
    vi.spyOn(coursesApi, 'create').mockResolvedValue(makeCourse({ id: 'a', name: 'A' }))
    await courses.create({ name: 'A', holes_count: 18 })
    expect(courses.courses.map((c) => c.id)).toEqual(['a', 'b'])
    vi.spyOn(coursesApi, 'get').mockResolvedValue(makeCourse({ id: 'b', name: 'B' }))
    await courses.loadOne('b')
    vi.spyOn(coursesApi, 'update').mockResolvedValue(makeCourse({ id: 'b', name: 'B2' }))
    await courses.update('b', { name: 'B2' })
    expect(courses.current?.name).toBe('B2')
    expect(courses.courses[1]?.name).toBe('B2')
    vi.spyOn(coursesApi, 'putHoles').mockResolvedValue(makeCourse({ id: 'b', name: 'B3' }))
    await courses.saveHoles('b', [])
    expect(courses.current?.name).toBe('B3')
  })

  it('creates, updates and deletes tees on the current course', async () => {
    const courses = useCoursesStore()
    courses.current = makeCourse({ tees: [makeTee({ id: 't1', sort_order: 1 })] })
    vi.spyOn(coursesApi, 'createTee').mockResolvedValue(makeTee({ id: 't0', sort_order: 0 }))
    await courses.createTee('course-1', {} as never)
    expect(courses.current?.tees.map((t) => t.id)).toEqual(['t0', 't1'])
    vi.spyOn(coursesApi, 'updateTee').mockResolvedValue(makeTee({ id: 't1', name: 'Red', sort_order: 1 }))
    await courses.updateTee('course-1', 't1', { name: 'Red' })
    expect(courses.current?.tees[1]?.name).toBe('Red')
    vi.spyOn(coursesApi, 'deleteTee').mockResolvedValue(undefined)
    await courses.deleteTee('course-1', 't0')
    expect(courses.current?.tees.map((t) => t.id)).toEqual(['t1'])
  })

  it('ignores tee changes for another or missing course', async () => {
    const courses = useCoursesStore()
    vi.spyOn(coursesApi, 'createTee').mockResolvedValue(makeTee())
    await courses.createTee('course-1', {} as never)
    expect(courses.current).toBeNull()
    courses.current = makeCourse({ id: 'other' })
    await courses.createTee('course-1', {} as never)
    expect(courses.current.tees).toHaveLength(1)
  })
})
