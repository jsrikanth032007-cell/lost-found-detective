export type ItemKind = 'lost' | 'found'

export interface ItemPublic {
  id: number
  case_code: string
  kind: ItemKind
  title: string
  public_description: string
  category: string
  brand: string
  colours: string[]
  distinctive_marks: string[]
  visible_text: string
  condition: string
  redactions: string[]
  image_url: string | null
  campus_zone: string
  campus_zone_name: string
  event_time: string
  status: string
  has_finder_secret: boolean
  created_at: string
  recovered_at?: string | null
}

export interface SignalBreakdown {
  text_embedding: number
  image_attributes: number
  location_proximity: number
  time_plausibility: number
  category: number
}

export interface SignalExplanations {
  text_embedding: string
  image_attributes: string
  location_proximity: string
  time_plausibility: string
  category: string
  summary: string
}

export interface MatchPublic {
  id: number
  lost_item: ItemPublic
  found_item: ItemPublic
  score: number
  confidence: 'High' | 'Medium' | 'Low'
  signal_breakdown: SignalBreakdown
  explanations: SignalExplanations
  status: string
  staff_override_note?: string | null
  verification_status?: string | null
  attempts_used: number
  max_attempts: number
  pickup_code?: string | null
  safe_meeting_point?: string | null
  created_at: string
}

export interface PublicQuestion {
  id: string
  prompt: string
  source: string
}

export interface VerificationStart {
  match_id: number
  status: string
  attempts_used: number
  max_attempts: number
  questions: PublicQuestion[]
  abuse_flags: string[]
}

export interface GradedQuestion {
  question_id: string
  prompt: string
  score: number
  passed: boolean
  reason: string
}

export interface HandoverOutput {
  match_id: number
  pickup_code: string
  qr_svg: string
  safe_meeting_point: string
  status: string
}

export interface VerifyAnswersResult {
  match_id: number
  passed: boolean
  average_score: number
  attempts_used: number
  max_attempts: number
  escalated: boolean
  abuse_flags: string[]
  per_question: GradedQuestion[]
  summary: string
  handover?: HandoverOutput | null
  unlocked_contacts?: Record<string, string> | null
  claim_token?: string | null
}

export interface AgentTraceEvent {
  id?: number
  run_id: string
  item_id?: number | null
  match_id?: number | null
  agent_name: string
  state: string
  message: string
  payload?: Record<string, unknown>
  created_at?: string
  timestamp?: string
}

export interface CampusZoneNode {
  id: string
  name: string
  safe_desk: string
  x: number
  y: number
  neighbors: string[]
}

export interface StaffStats {
  total_items: number
  lost_count: number
  found_count: number
  matched_count: number
  verified_count: number
  handed_over_count: number
  escalated_count: number
  average_recovery_hours: number | null
  ai_mode: string
}

export interface DuplicateCandidate {
  source_id: number
  source_code: string
  duplicate_id: number
  duplicate_code: string
  title: string
  similarity: number
  kind: string
}

export interface NotificationItem {
  id: number
  match_id?: number | null
  recipient_role: string
  channel: 'in_app' | 'email_smtp' | 'telegram'
  recipient_mask: string
  subject: string
  body: string
  created_at: string
}

export interface AuditLogItem {
  id: number
  actor: string
  action: string
  entity_type: string
  entity_id: number
  details: Record<string, unknown>
  created_at: string
}

