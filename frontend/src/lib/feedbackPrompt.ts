/** Gentle in-app feedback prompt (SPEC §3.13, ADR-0028): after the 20th approved scan, at most once per 60 days. */

export const PROMPT_MIN_APPROVED_SCANS = 20
export const PROMPT_INTERVAL_DAYS = 60
const DAY_MS = 86_400_000
const KEY_PREFIX = 'cardsnap.feedbackPrompt.'

export interface PromptInputs {
  /** Approved scans this user captured or reviewed in the current club (GET /feedback → prompt.approved_scans). */
  approvedScans: number
  /** Latest feedback this user submitted anywhere (server), ISO date-time. */
  lastSubmittedAt: string | null
  /** Latest time this device showed or the user dismissed the prompt (local), ISO date-time. */
  lastPromptedAt: string | null
  now: Date
}

function daysSince(iso: string | null, now: Date): number {
  if (!iso) {
    return Number.POSITIVE_INFINITY
  }
  const time = Date.parse(iso)
  return Number.isNaN(time) ? Number.POSITIVE_INFINITY : (now.getTime() - time) / DAY_MS
}

export function shouldPrompt(inputs: PromptInputs): boolean {
  if (inputs.approvedScans < PROMPT_MIN_APPROVED_SCANS) {
    return false
  }
  return (
    daysSince(inputs.lastSubmittedAt, inputs.now) >= PROMPT_INTERVAL_DAYS &&
    daysSince(inputs.lastPromptedAt, inputs.now) >= PROMPT_INTERVAL_DAYS
  )
}

export interface KeyValueStore {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

export function promptKey(userId: string): string {
  return `${KEY_PREFIX}${userId}`
}

export function readLastPrompted(store: KeyValueStore | null, userId: string): string | null {
  try {
    return store?.getItem(promptKey(userId)) ?? null
  } catch {
    return null
  }
}

/** Remember that the prompt was shown (or dismissed) so it stays quiet for PROMPT_INTERVAL_DAYS on this device. */
export function rememberPrompted(store: KeyValueStore | null, userId: string, now: Date): void {
  try {
    store?.setItem(promptKey(userId), now.toISOString())
  } catch {
    // Private mode or quota: the server-side last_submitted_at still limits the prompt.
  }
}
