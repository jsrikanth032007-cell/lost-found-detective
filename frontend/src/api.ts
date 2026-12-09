import type {
  AgentTraceEvent,
  AuditLogItem,
  CampusZoneNode,
  DuplicateCandidate,
  HandoverOutput,
  ItemPublic,
  MatchPublic,
  NotificationItem,
  StaffStats,
  VerificationStart,
  VerifyAnswersResult,
} from './types'

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, '') || ''

export const HAS_EXTERNAL_BACKEND = Boolean(RAW_BASE)

export function resolveApiUrl(path: string): string {
  if (!RAW_BASE) return path
  return `${RAW_BASE}${path.startsWith('/') ? path : `/${path}`}`
}

export function resolveMediaUrl(url: string | null | undefined): string | undefined {
  if (!url) return undefined
  if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('data:')) {
    return url
  }
  return resolveApiUrl(url)
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(resolveApiUrl(url), init)
  if (!res.ok) {
    const errText = await res.text()
    let message = `Request failed (${res.status})`
    try {
      const parsed = JSON.parse(errText)
      message = parsed.detail || message
    } catch {
      if (errText) message = errText
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export const api = {
  getCampusGraph: () => req<{ zones: CampusZoneNode[] }>('/api/campus-graph'),
  listItems: (params?: { kind?: string; status?: string }) => {
    const qs = new URLSearchParams()
    if (params?.kind) qs.set('kind', params.kind)
    if (params?.status) qs.set('status', params.status)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return req<ItemPublic[]>(`/api/items${suffix}`)
  },
  createItem: (formData: FormData) =>
    req<{ run_id: string; item: ItemPublic; matches: MatchPublic[] }>('/api/items', {
      method: 'POST',
      body: formData,
    }),
  listMatches: () => req<MatchPublic[]>('/api/matches'),
  startVerification: (matchId: number) =>
    req<VerificationStart>(`/api/matches/${matchId}/verify/start`, { method: 'POST' }),
  submitVerification: (matchId: number, answers: { question_id: string; answer: string }[]) =>
    req<VerifyAnswersResult>(`/api/matches/${matchId}/verify/answer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers }),
    }),
  getHandover: (matchId: number, claimToken?: string | null) =>
    req<{
      handover: HandoverOutput
      unlocked_contacts: Record<string, string>
      handed_over_at?: string | null
      authorized?: boolean
    }>(
      `/api/matches/${matchId}/handover${claimToken ? `?token=${encodeURIComponent(claimToken)}` : ''}`
    ),
  confirmHandover: (matchId: number) =>
    req<{ match_id: number; pickup_code: string; status: string; handed_over_at: string; safe_meeting_point: string }>(
      `/api/matches/${matchId}/handover/confirm`,
      { method: 'POST' }
    ),
  getStaffStats: () => req<StaffStats>('/api/staff/stats'),
  getDuplicates: () => req<DuplicateCandidate[]>('/api/staff/duplicates'),
  staffOverride: (match_id: number, action: 'approve_handover' | 'reject_match', note: string) =>
    req<{ status: string; match: MatchPublic }>('/api/staff/override', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ match_id, action, note }),
    }),
  staffForceMatch: (lost_item_id: number, found_item_id: number, note: string) =>
    req<MatchPublic>('/api/staff/force-match', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lost_item_id, found_item_id, note }),
    }),
  getAuditLogs: () => req<AuditLogItem[]>('/api/staff/audit'),
  getNotifications: (channel?: string) =>
    req<NotificationItem[]>(`/api/notifications${channel ? `?channel=${channel}` : ''}`),
  getTraces: () => req<AgentTraceEvent[]>('/api/traces'),
  runDemo: () =>
    req<{
      message: string
      run_ids: string[]
      lost_item: ItemPublic
      found_item: ItemPublic
      matches: MatchPublic[]
    }>('/api/demo/run', { method: 'POST' }),
}

export function getAgentWebSocketUrl(): string {
  if (RAW_BASE) {
    const wsBase = RAW_BASE.replace(/^https:/, 'wss:').replace(/^http:/, 'ws:')
    return `${wsBase}/ws/agents`
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws/agents`
}
