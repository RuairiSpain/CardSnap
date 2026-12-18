import { api, putBlob } from '../client'
import type { UploadRequest, UploadTicket } from '../types'

export const uploadsApi = {
  create: (body: UploadRequest, clubId?: string) => api.post<UploadTicket>('/uploads', body, { clubId }),
  /** POST /uploads then PUT the bytes to the SAS URL. Returns the upload id. */
  async uploadImage(
    blob: Blob,
    purpose: UploadRequest['purpose'],
    courseId: string | null = null,
    clubId?: string
  ): Promise<string> {
    const contentType = blob.type === 'image/png' ? 'image/png' : 'image/jpeg'
    const ticket = await uploadsApi.create(
      { purpose, content_type: contentType, size_bytes: blob.size, course_id: courseId },
      clubId
    )
    await putBlob(ticket, blob)
    return ticket.upload_id
  }
}
