export type Language = 'en' | 'hi' | 'hi-en'
export type Mode = 'fixture' | 'live'
export type HandoffStatus = 'REQUESTED' | 'QUEUED' | 'ACKNOWLEDGED' | 'CONNECTED' | 'FALLBACK_OPEN' | 'RESOLVED'
export type Handoff = { owner_role?: string; owned_here?: boolean; id: string; level: 'E1' | 'E2'; status: HandoffStatus; summary?: string; reason?: string; exact_phrase?: string }
export type Call = {
  call_id: string
  caller_label: string
  language: Language
  intent: string | null
  state: string
  started_at: string
  ended_at: string | null
  verification: string
  appointment_updated: boolean
  handoff: Handoff | null
}
export type StaffEvent = { seq: number; type: string; ts: string; call_id: string; data: Record<string, unknown> }
export type CallDetail = Call & { extracted_fields: Record<string, string>; timeline: StaffEvent[] }
export type Role = 'front_desk' | 'nurse' | 'supervisor'
export type Snapshot = { cursor: number; calls: Call[]; counts: { active: number; open_escalations: number; completed: number }; role: Role }
export type CallStart = { call_id: string; room_url: string | null; room_token: string | null; mode: Mode; disclosure: string }
export type Utterance = { text: string; lang: Language }
export type TurnResult = { check_in?: boolean; media_attempt?: string; utterances: Utterance[]; state: string; interruption: boolean; handoff_status: HandoffStatus | null }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
    signal,
  })
  const text = await response.text()
  let data: { detail?: unknown } = {}
  try { data = text ? JSON.parse(text) : {} } catch { /* a proxy or server error page is not JSON */ }
  if (!response.ok) throw new ApiError(response.status, typeof data.detail === 'string' ? data.detail
    : response.status >= 500 ? 'The service is having trouble right now. Please try again.' : 'Request could not be completed')
  return data as T
}

export const stateLabels: Record<string, string> = {
  S00: 'Call received', S01: 'AI disclosure', S02: 'Understanding request', S03: 'Urgency check',
  S04: 'Identity lookup', S05: 'Identity verification', S06: 'Registration', S07: 'Intake',
  S08: 'Department selection', S09: 'Available slots', S10: 'Awaiting confirmation',
  S11: 'Appointment updated', S12: 'Arrival and check-in', S13: 'Queue status', S14: 'Bill or report status',
  S15: 'Follow-up', S16: 'Handoff pending', S17: 'Staff accepted', S18: 'Checking tool outcome',
  S19: 'Call ended', S20: 'Fallback open',
}

export const handoffLabels: Record<HandoffStatus, string> = {
  REQUESTED: 'Staff requested', QUEUED: 'Staff alerted', ACKNOWLEDGED: 'Staff accepted',
  CONNECTED: 'Connected to staff', FALLBACK_OPEN: 'Fallback open', RESOLVED: 'Resolved',
}

export const languageLabels: Record<Language, string> = { en: 'English', hi: 'हिन्दी', 'hi-en': 'Hinglish' }

export function label(value: string) {
  return value.replace(/[._]/g, ' ').replace(/^./, first => first.toUpperCase())
}
