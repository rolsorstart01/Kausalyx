// Typed client for the Kausalyx API. Shapes mirror backend/kausalyx (reconstruct.py, graph.py, service.py).

export type Severity = 'informational' | 'low' | 'medium' | 'high' | 'critical'
export type Role = 'viewer' | 'analyst' | 'admin'
export type Basis = 'observed' | 'inferred'
export const LEVELS: Severity[] = ['informational', 'low', 'medium', 'high', 'critical']
export const LADDER = [
  'isolated_anomaly',
  'related_activity',
  'suspected_coordinated_incident',
  'confirmed_policy_violation',
  'confirmed_security_incident',
] as const

export interface User { username: string; role: Role }

export interface IncidentSummary {
  id: string; classification: string; score: number; severity: Severity; engine_severity: Severity
  agents: string[]; events: number; first_event_ts: string | null; detected_event_ts: string | null
  detected_wall: string | null; status: string; assignee: string | null; confirmed: boolean; simulated: boolean
  chain_status?: ChainStatus
}

export type ChainStatus = 'confirmed_observed' | 'partially_observed' | 'inferred' | 'unverified_hypothesis'

export interface EventRow {
  event_id: string; timestamp: string; agent_id: string; workload_id: string; sandbox_id: string; host_id: string
  category: string; event_type: string; resource: string; action: string; expected_policy: string; observed: string
  source: string; metadata: Record<string, unknown>; integrity: 'verified' | 'unsigned' | 'invalid'
  simulated: boolean; anomaly: number; severity: Severity; stage: string; rarity: number; novel_for_role: boolean
  notable: boolean; findings: Finding[]; incident_id?: string | null
}
export interface Finding { kind: string; detail: string; severity: Severity }

export type EvidenceClass = 'observed' | 'correlated' | 'inferred'
export interface Statement { id: string; kind: 'observed' | 'link' | 'hypothesis' | 'unknown'; text: string; evidence_events: string[]; relationships: string[]; evidence_class?: EvidenceClass }
export interface Relationship { id: string; a: string; b: string; rule: string; strength: number; basis: Basis; evidence: Record<string, unknown>
  evidence_class?: EvidenceClass; order_uncertain?: boolean; dt_seconds?: number | null; explanation?: string }
export interface TimelineItem extends Omit<EventRow, 'timestamp' | 'workload_id' | 'metadata'> { ts: string; why_notable: string[]; links_in: unknown[]; late?: boolean; late_by_s?: number }
export interface ReconAgent { agent_id: string; role: string | null; sandbox_id: string; host_id: string; workload_id: string; events: number; first_ts: string; last_ts: string; stages: string[] }

export interface Reconstruction {
  incident_id: string; classification: string; severity: Severity; severity_engine?: Severity; score: number
  score_breakdown: Record<string, number>; summary: string; what_happened: Statement[]; agents: ReconAgent[]
  first_suspicious_event: { event_id: string; ts: string; agent_id: string; reasons: string[] } | null
  timeline: TimelineItem[]; relationships: Relationship[]
  boundaries_violated: { kind: string; detail: string; event_id: string; basis: Basis; relationship_id?: string }[]
  resources_affected: string[]; statements: Statement[]
  uncertainties: { kind: string; text: string; relationships?: string[] }[]
  next_steps: string[]; stages: string[]
  baseline_comparison: { max_single_event_severity: Severity; single_event_alerts: number; events_below_alert_threshold: number }
  detection: { first_event_ts: string; provisional_at_event_ts: string; event_time_to_detection_s: number }
  simulated: boolean
  chain_status?: ChainStatus; unobserved?: string[]; impact_indicators?: string[]; engine_notes?: string[]
  completeness?: Completeness; explanation?: Explanation
}

export interface Completeness {
  rating: 'complete' | 'partial' | 'degraded'; reasons: string[]; hosts: string[]; sources: string[]
  telemetry_gaps: string[]; late_events: { event_id: string; late_by_s: number }[]; integrity_failed: string[]; unsigned: string[]
  missing_stages: string[]; collector_limitations: { collector: string; host_id: string; capability: string; statement: string }[]; note: string
}
export type ExplainLabel = 'observed' | 'correlated' | 'inferred' | 'suspected' | 'unverified'
export interface ExplainItem { label: ExplainLabel; text?: string; evidence_events?: string[]; relationships?: string[]; [k: string]: unknown }
export interface Explanation {
  incident_summary: ExplainItem; suspected_behaviour: ExplainItem[]; agents_involved: ExplainItem[]; event_sequence: ExplainItem[]
  key_relationships: ExplainItem[]; supporting_evidence: ExplainItem[]; alternative_benign_explanations: ExplainItem[]
  missing_evidence: ExplainItem[]; recommended_investigation_steps: ExplainItem[]
  confidence: { level: 'high' | 'medium' | 'low'; text: string; completeness: string; chain_status: string }
}
export interface StatusChange { from_status: string | null; to_status: string; actor: string; at: number; note: string | null }

// v1 lifecycle; mirrors backend/kausalyx/response.py TRANSITIONS ("confirmed" only via the admin confirm action)
export const TRANSITIONS: Record<string, string[]> = {
  new: ['investigating', 'benign', 'resolved'], investigating: ['benign', 'resolved'], confirmed: ['resolved'],
  benign: ['reopened', 'resolved'], resolved: ['reopened'], reopened: ['investigating', 'benign', 'resolved'],
}

export interface GraphNode {
  id: string; kind: string; label: string; role?: string; event_id?: string; agent_id?: string; ts?: string
  category?: string; resource?: string; stage?: string; anomaly?: number; severity?: Severity; notable?: boolean
  integrity?: string; findings?: string[]; simulated?: boolean
}
export interface GraphEdge { id: string; source: string; target: string; relation: string; basis: Basis; confidence: number; evidence_events: string[]
  evidence_class?: EvidenceClass; order_uncertain?: boolean; explanation?: string; source_ts?: string; target_ts?: string }
export interface Graph { nodes: GraphNode[]; edges: GraphEdge[]; relationship_ids: string[] }

export interface Notification { id: string; incident_id?: string; channel: string; destination: string; audience: string; created_at: number; status: string; provider_response: string; delivered_at?: number | null }
export interface IsolationRequest { id: string; incident_id: string; workload_id: string; requested_by: string; requested_at: number; reason: string; status: string; decided_by: string | null; decided_at: number | null; result: string | null }
export interface Workflow { id: string; status: string; assignee: string | null; containment: string | null; confirmed: number; severity_override: Severity | null; [k: string]: unknown }

export interface IncidentDetail {
  incident: IncidentSummary; workflow: Workflow; reconstruction: Reconstruction; notifications: Notification[]
  isolation_requests: IsolationRequest[]; audit: { seq: number; ts: number; actor: string; action: string; detail: string | null }[]
}

export interface Analyst {
  untrusted: true; experimental?: boolean; provider: string; status: 'model' | 'deterministic'; rejected_reason: string | null
  output: { summary: string; connections: { relationship_id: string; explanation: string }[]; timeline_summary: string; missing_evidence: string[]; investigation_questions: string[]; cited_event_ids: string[]
    observed_facts?: { statement: string; event_ids: string[] }[]
    hypotheses?: { statement: string; confidence: 'low' | 'medium' | 'high'; supporting_event_ids: string[] }[] }
}

export interface DemoState {
  running: boolean; scenario?: string; seed?: number; speed?: number; sent?: number; total?: number; description?: string
  result?: { injected_events: number; conventional_alerts_on_injected: number; max_single_event_severity: Severity; kausalyx_incidents: string[]; expected: string }
}

export interface Overview {
  events: number; simulated_events: number; time_range: [string | null, string | null]; agents: number
  incidents: IncidentSummary[]; open_incidents: number; conventional_alerts: number; ladder: Record<string, number>
  ingest: Record<string, number>; notifications: Notification[]; demo: DemoState; analyst_model: string | null; isolation_adapter: string
}

export interface Agent {
  agent_id: string; host_id: string; sandbox_id: string; workload_id: string; role: string | null; model: string | null
  events: number; notable_events: number; last_seen: string; simulated: boolean; source: string; incidents: string[]; isolated: boolean
}

export interface Policy { sandbox_id: string; read_paths: string[]; write_paths: string[]; egress_hosts: string[]; allowed_tools: string[] }
export interface Destination { id: string; channel: 'inapp' | 'email' | 'webhook'; target: string; audience: 'engineer' | 'manager'; min_severity: Severity; enabled: boolean }
export interface ConfigData {
  policies: Policy[]; engine: Record<string, number>; destinations: Destination[]; sources: { source: string; signing: string }[]
  ingest_token_configured: boolean; isolation_adapter: string; analyst_model: string | null; smtp_configured: boolean
  levels: Severity[]; detection_rules: { id: string; layer: string; description: string }[]
}

const TOKEN_KEY = 'kx.token'
export const session = {
  get token(): string | null { return sessionStorage.getItem(TOKEN_KEY) },
  set(token: string | null) { if (token) sessionStorage.setItem(TOKEN_KEY, token); else sessionStorage.removeItem(TOKEN_KEY) },
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

async function request<T>(method: string, path: string, body?: unknown, text = false): Promise<T> {
  const headers: Record<string, string> = {}
  if (session.token) headers.authorization = `Bearer ${session.token}`
  if (body !== undefined) headers['content-type'] = 'application/json'
  const res = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  if (res.status === 401 && path !== '/auth/login') {
    session.set(null)
    window.dispatchEvent(new Event('kx:logout'))
  }
  if (!res.ok) {
    let msg = res.statusText
    try {
      const j = (await res.json()) as { detail?: unknown }
      msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch { /* non-JSON error body */ }
    throw new ApiError(res.status, msg)
  }
  return (text ? res.text() : res.json()) as Promise<T>
}

export const api = {
  get: <T>(p: string) => request<T>('GET', p),
  post: <T>(p: string, b?: unknown) => request<T>('POST', p, b ?? {}),
  put: <T>(p: string, b: unknown) => request<T>('PUT', p, b),
  text: (p: string) => request<string>('GET', p, undefined, true),
  /** Every incident: /incidents returns at most 5,000 per page, so page until a short page arrives. */
  allIncidents: async (): Promise<IncidentSummary[]> => {
    const size = 5000
    const out: IncidentSummary[] = []
    for (let offset = 0; ; offset += size) {
      const page = await request<IncidentSummary[]>('GET', `/incidents?limit=${size}&offset=${offset}`)
      out.push(...page)
      if (page.length < size) return out
    }
  },
}

export type LiveMessage =
  | { type: 'event'; event: EventRow }
  | { type: 'incident_created' | 'incident_updated'; incident: IncidentSummary }
  | { type: 'notification'; notification: Notification }
  | { type: 'demo'; demo: DemoState }
  | { type: 'workflow'; incident_id: string | null }
  | { type: 'reset' }
  | { type: 'hello' | 'ping'; seq: number }

export function connectLive(onMessage: (m: LiveMessage) => void, onState: (open: boolean) => void): () => void {
  let ws: WebSocket | null = null
  let stopped = false
  let retry = 1000
  let connectedBefore = false
  const open = () => {
    if (stopped || !session.token) return
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    ws = new WebSocket(`${proto}://${location.host}/api/ws`)
    // the token goes in the first message, never in the URL (keeps it out of logs and history)
    ws.onopen = () => { ws?.send(JSON.stringify({ token: session.token })); retry = 1000; onState(true) }
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data as string) as LiveMessage
      // after any reconnect (including a server close for falling behind, code 4409) updates may have been
      // missed: treat the new session's hello as a reset so views reload their state from the REST API
      if (m.type === 'hello') { if (connectedBefore) onMessage({ type: 'reset' }); connectedBefore = true; return }
      if (m.type === 'ping') return
      onMessage(m)
    }
    ws.onclose = () => { onState(false); if (!stopped) setTimeout(open, (retry = Math.min(retry * 2, 15000))) }
  }
  open()
  return () => { stopped = true; ws?.close() }
}

// ---------------------------------------------------------------- formatting helpers
export const label = (s: string) => s.replace(/_/g, ' ')
export const time = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleTimeString([], { hour12: false }) : '—')
export const dateTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString([], { hour12: false, month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—'
export const epoch = (s: number | null | undefined) => (s ? dateTime(new Date(s * 1000).toISOString()) : '—')
export const ago = (iso: string | null | undefined) => {
  if (!iso) return '—'
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return `${Math.round(s)}s ago`
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}
export const duration = (s: number) => (s < 90 ? `${Math.round(s)}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`)
