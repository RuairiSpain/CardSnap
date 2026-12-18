import { defineStore } from 'pinia'
import { ref } from 'vue'
import { coursesApi } from '../api/endpoints/courses'
import type { Course, CourseCreate, CourseHole, Tee, TeeWrite } from '../api/types'

export const useCoursesStore = defineStore('courses', () => {
  const courses = ref<Course[]>([])
  const current = ref<Course | null>(null)
  const loading = ref(false)

  async function load(includeArchived = false): Promise<Course[]> {
    loading.value = true
    try {
      courses.value = await coursesApi.list(includeArchived)
      return courses.value
    } finally {
      loading.value = false
    }
  }

  async function ensureLoaded(): Promise<Course[]> {
    return courses.value.length ? courses.value : load()
  }

  async function loadOne(courseId: string): Promise<Course> {
    current.value = await coursesApi.get(courseId)
    return current.value
  }

  function upsert(course: Course): void {
    const index = courses.value.findIndex((c) => c.id === course.id)
    if (index >= 0) {
      courses.value.splice(index, 1, course)
    } else {
      courses.value = [...courses.value, course].sort((a, b) => a.name.localeCompare(b.name))
    }
    if (current.value?.id === course.id) {
      current.value = course
    }
  }

  async function create(body: CourseCreate): Promise<Course> {
    const course = await coursesApi.create(body)
    upsert(course)
    return course
  }

  async function update(courseId: string, body: { name?: string; archived?: boolean }): Promise<Course> {
    const course = await coursesApi.update(courseId, body)
    upsert(course)
    return course
  }

  async function saveHoles(courseId: string, holes: CourseHole[]): Promise<Course> {
    const course = await coursesApi.putHoles(courseId, holes)
    upsert(course)
    return course
  }

  function replaceTee(courseId: string, tee: Tee | null, removedId?: string): void {
    const course = current.value
    if (!course || course.id !== courseId) {
      return
    }
    let tees = course.tees.filter((t) => t.id !== (removedId ?? tee?.id))
    if (tee) {
      tees = [...tees, tee].sort((a, b) => a.sort_order - b.sort_order)
    }
    current.value = { ...course, tees }
  }

  async function createTee(courseId: string, body: TeeWrite): Promise<Tee> {
    const tee = await coursesApi.createTee(courseId, body)
    replaceTee(courseId, tee)
    return tee
  }

  async function updateTee(courseId: string, teeId: string, body: Partial<TeeWrite>): Promise<Tee> {
    const tee = await coursesApi.updateTee(courseId, teeId, body)
    replaceTee(courseId, tee)
    return tee
  }

  async function deleteTee(courseId: string, teeId: string): Promise<void> {
    await coursesApi.deleteTee(courseId, teeId)
    replaceTee(courseId, null, teeId)
  }

  function byId(courseId: string | null | undefined): Course | undefined {
    return courses.value.find((c) => c.id === courseId)
  }

  return {
    courses,
    current,
    loading,
    load,
    ensureLoaded,
    loadOne,
    create,
    update,
    saveHoles,
    createTee,
    updateTee,
    deleteTee,
    byId
  }
})
