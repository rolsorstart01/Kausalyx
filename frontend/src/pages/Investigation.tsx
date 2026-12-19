import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Bot, Network, ShieldOff } from 'lucide-react'
import { api, dateTime, duration, epoch, label, LEVELS, time, TRANSITIONS, type Analyst, type ExplainItem, type IncidentDetail, type Reconstruction, type Severity, type StatusChange } from '../api'
import { can, useAction, useApp, useFetch } from '../hooks'
import { ClassChip, Empty, ErrorNote, EvidenceIds, IntegrityChip, Panel, SevChip, SimChip } from '../components/ui'

type Tab = 'reconstruction' | 'explanation' | 'evidence' | 'analyst' | 'response'

export function Investigation() {
  const { iid = '' } = useParams()
  const { data: d, error, reload } = useFetch<IncidentDetail>(`/incidents/${iid}`)
  const [tab, setTab] = useState<Tab>('reconstruction')
  const [focus, setFocus] = useState<string | null>(null)
  if (!d) return <div className="page"><ErrorNote error={error} /></div>
  const r = d.reconstruction
  const inc = d.incident
  const pick = (id: string) => { setFocus(id); setTab('reconstruction'); setTimeout(() => document.getElementById(`tl-${id}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 50) }

  return (
    <div className="page">
      <header className="inv-head">
        <div className="grid" style={{ gap: 8 }}>
          <div className="inv-title"><h1 className="mono">{inc.id}</h1><ClassChip c={r.classification} /><SevChip sev={r.severity} />{r.simulated && <SimChip />}<span className="chip">{label(inc.status)}</span></div>
          <p className="muted" style={{ maxWidth: 860 }}>{r.summary}</p>
          <p className="faint">
            First event {dateTime(r.detection.first_event_ts)} · provisional detection after {duration(r.detection.event_time_to_detection_s)} of activity ·
            score {r.score.toFixed(2)} · {inc.assignee ? `assigned to ${inc.assignee}` : 'unassigned'}
            {r.severity_engine && ` · severity escalated from ${r.severity_engine}`}
          </p>
        </div>
        <Link className="btn" to={`/graph/${inc.id}`}><Network size={14} />Open graph</Link>
      </header>

      {r.classification === 'suspected_coordinated_incident' && (
        <div className="notice amber">This is a <b>suspected</b> coordinated incident: the activity is linked by evidence, but intent has not been established. Confirmation requires independent verification by an administrator.</div>
      )}

      <div className="tabs" role="tablist">
        {(['reconstruction', 'explanation', 'evidence', 'analyst', 'response'] as Tab[]).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} type="button" onClick={() => setTab(t)}>
            {t === 'analyst' ? <><Bot size={14} />AI analyst</> : label(t)}
          </button>
        ))}
      </div>

      {tab === 'reconstruction' && <ReconView r={r} focus={focus} onPick={pick} />}
      {tab === 'explanation' && <ExplanationView r={r} onPick={pick} />}
      {tab === 'evidence' && <Statements r={r} onPick={pick} />}
      {tab === 'analyst' && <AnalystView iid={inc.id} onPick={pick} />}
      {tab === 'response' && <Response d={d} reload={reload} />}
    </div>
  )
}

function Q({ n, q, children }: { n: number; q: string; children: React.ReactNode }) {
  return <Panel title={<><span className="faint mono">{n}</span>&nbsp; {q}</>}>{children}</Panel>
}

const PROCESS_CATS = new Set(['process', 'tool'])

function ReconView({ r, focus, onPick }: { r: Reconstruction; focus: string | null; onPick: (id: string) => void }) {
  const unknown = r.statements.filter((s) => s.kind === 'unknown')
  const [fAgent, setFAgent] = useState(''), [fType, setFType] = useState(''), [fProc, setFProc] = useState('')
  const [fFrom, setFFrom] = useState(''), [fTo, setFTo] = useState(''), [fLate, setFLate] = useState(false)
  const agents = [...new Set(r.timeline.map((t) => t.agent_id))].sort()
  const types = [...new Set(r.timeline.map((t) => t.event_type))].sort()
  const procs = [...new Set(r.timeline.filter((t) => PROCESS_CATS.has(t.category)).map((t) => t.resource ?? ''))].filter(Boolean).sort()
  const hhmm = (iso: string) => time(iso).slice(0, 5)
  const shown = r.timeline.filter((t) => (!fAgent || t.agent_id === fAgent) && (!fType || t.event_type === fType)
    && (!fProc || (PROCESS_CATS.has(t.category) && t.resource === fProc)) && (!fLate || t.late)
    && (!fFrom || hhmm(t.ts) >= fFrom) && (!fTo || hhmm(t.ts) <= fTo))
  return (
    <div className="inv-cols">
      <div className="grid">
        <Q n={1} q="What happened?">
          {r.what_happened.map((s) => <StatementRow key={s.id} s={s} onPick={onPick} />)}
        </Q>
        <Q n={2} q="In what order?">
          <div className="filters" style={{ margin: '-14px -14px 0' }}>
            <select className="input" value={fAgent} onChange={(e) => setFAgent(e.target.value)} aria-label="Filter by agent"><option value="">All agents</option>{agents.map((a) => <option key={a}>{a}</option>)}</select>
            <select className="input" value={fProc} onChange={(e) => setFProc(e.target.value)} aria-label="Filter by process" disabled={!procs.length}><option value="">All processes</option>{procs.map((p) => <option key={p}>{p}</option>)}</select>
            <select className="input" value={fType} onChange={(e) => setFType(e.target.value)} aria-label="Filter by event type"><option value="">All event types</option>{types.map((t) => <option key={t}>{t}</option>)}</select>
            <input className="input" type="time" value={fFrom} onChange={(e) => setFFrom(e.target.value)} aria-label="From time (local)" />
            <input className="input" type="time" value={fTo} onChange={(e) => setFTo(e.target.value)} aria-label="To time (local)" />
            <label className="row muted"><input type="checkbox" checked={fLate} onChange={(e) => setFLate(e.target.checked)} />Late arrivals only</label>
            <span className="faint">{shown.length} of {r.timeline.length}</span>
          </div>
          <div className="timeline" style={{ margin: '0 -14px -14px' }}>
            {shown.length === 0 && <Empty>No events match these filters.</Empty>}
            {shown.map((t) => (
              <div key={t.event_id} id={`tl-${t.event_id}`} className={`tl-item ${focus === t.event_id ? 'sel' : ''}`} onClick={() => onPick(t.event_id)}>
                <span className="mono faint">{time(t.ts)}</span>
                <span className="rail"><span className={`dot ${t.findings.length ? 'red' : t.notable ? 'amber' : ''}`} /></span>
                <span>
                  <span className="mono">{t.agent_id}</span> · {t.event_type} <span className="mono muted">{t.resource}</span>
                  <span className="row" style={{ marginTop: 3 }}><SevChip sev={t.severity} /><IntegrityChip v={t.integrity} />{t.late && <span className="chip amber" title="Arrived after later events had already been received">late +{Math.round(t.late_by_s ?? 0)}s</span>}<span className="faint">{t.stage ? `stage ${t.stage} · ` : ""}anomaly {t.anomaly.toFixed(2)}</span></span>
                  {focus === t.event_id && t.why_notable.length > 0 && <ul className="faint" style={{ margin: '6px 0 0', paddingLeft: 16 }}>{t.why_notable.map((w) => <li key={w}>{w}</li>)}</ul>}
                </span>
              </div>
            ))}
          </div>
        </Q>
        <Q n={3} q="How are the events connected?">
          <div className="table-wrap" style={{ margin: '-14px' }}><table className="data">
            <thead><tr><th>Link</th><th>Evidence class</th><th>Strength</th><th>Evidence</th></tr></thead>
            <tbody>{r.relationships.map((x) => (
              <tr key={x.id}>
                <td>{label(x.rule)}<div className="faint">{x.explanation ?? String(x.evidence.detail ?? '')}</div></td>
                <td><span className={`chip ${(x.evidence_class ?? x.basis) === 'observed' ? 'green' : ''}`}>{x.evidence_class ?? x.basis}</span>
                  {x.order_uncertain && <span className="chip amber" title="The two events are within the tolerated clock skew; which came first is not certain">order uncertain</span>}</td>
                <td className="mono">{x.strength.toFixed(2)}</td>
                <td><EvidenceIds ids={[x.a, x.b]} onPick={onPick} /></td>
              </tr>
            ))}</tbody>
          </table></div>
        </Q>
        <Q n={4} q="Which boundaries or policies were crossed?">
          {r.boundaries_violated.length === 0 ? <p className="faint">No boundary crossings recorded.</p> : (
            <ul style={{ margin: 0, paddingLeft: 16 }}>{r.boundaries_violated.map((b, i) => (
              <li key={i}>{label(b.kind)}: {b.detail} <span className={`chip ${b.basis === 'observed' ? 'green' : ''}`}>{b.basis}</span> <EvidenceIds ids={[b.event_id]} onPick={onPick} /></li>
            ))}</ul>
          )}
        </Q>
        <Q n={5} q="What is uncertain or unknown?">
          {r.completeness && (
            <div style={{ marginBottom: 10 }}>
              <div className="row"><span className="faint">Telemetry completeness</span>
                <span className={`chip ${r.completeness.rating === 'complete' ? 'green' : r.completeness.rating === 'partial' ? 'amber' : 'red'}`}>{r.completeness.rating}</span></div>
              <ul className="faint" style={{ margin: '6px 0 0', paddingLeft: 16 }}>{r.completeness.reasons.map((x) => <li key={x}>{x}</li>)}
                {r.completeness.collector_limitations.map((l) => <li key={l.collector + l.capability}>{l.collector}: {label(l.capability)} {l.statement}</li>)}</ul>
              <p className="faint" style={{ marginTop: 4 }}>{r.completeness.note}</p>
            </div>
          )}
          <ul style={{ margin: 0, paddingLeft: 16 }}>
            {r.uncertainties.map((u, i) => <li key={i}>{u.text}</li>)}
            {unknown.map((s) => <li key={s.id}>{s.text}</li>)}
          </ul>
          {r.uncertainties.length + unknown.length === 0 && <p className="faint">Nothing flagged.</p>}
        </Q>
      </div>
      <div className="grid">
        <Q n={6} q="Which agents were involved?">
          {r.agents.map((a) => (
            <div key={a.agent_id} style={{ marginBottom: 10 }}>
              <div className="mono">{a.agent_id}</div>
              <div className="faint">{a.role} · {a.sandbox_id} · {a.host_id} · {a.events} events · {a.stages.join(' → ')}</div>
            </div>
          ))}
        </Q>
        <Q n={7} q="When did it start?">
          {r.first_suspicious_event ? (
            <>
              <div className="mono">{dateTime(r.first_suspicious_event.ts)} · {r.first_suspicious_event.agent_id}</div>
              <EvidenceIds ids={[r.first_suspicious_event.event_id]} onPick={onPick} />
              <ul className="faint" style={{ paddingLeft: 16 }}>{r.first_suspicious_event.reasons.map((x) => <li key={x}>{x}</li>)}</ul>
            </>
          ) : <p className="faint">Unknown.</p>}
        </Q>
        <Q n={8} q="What was affected?">
          <ul className="mono" style={{ margin: 0, paddingLeft: 16 }}>{r.resources_affected.map((x) => <li key={x}>{x}</li>)}</ul>
        </Q>
        <Q n={9} q="What should happen next?">
          <ol style={{ margin: 0, paddingLeft: 18 }}>{r.next_steps.map((x) => <li key={x}>{x}</li>)}</ol>
        </Q>
        <Panel title="Why conventional rules missed it">
          <p className="muted">Highest single-event severity: <SevChip sev={r.baseline_comparison.max_single_event_severity} />. {r.baseline_comparison.single_event_alerts} of {r.timeline.length} incident events would have raised a single-event alert on their own.</p>
          <div className="grid" style={{ marginTop: 10, gap: 6 }}>
            {Object.entries(r.score_breakdown).filter(([k]) => k !== 'stages_in_order').map(([k, v]) => (
              <div key={k}><div className="row" style={{ justifyContent: 'space-between' }}><span className="faint">{k}</span><span className="mono">{v.toFixed(2)}</span></div><div className="score-bar"><span style={{ width: `${v * 100}%` }} /></div></div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  )
}

function ExplainRows({ items, onPick }: { items: ExplainItem[]; onPick: (id: string) => void }) {
  if (!items.length) return <p className="faint">None.</p>
  return (
    <>{items.map((it, i) => {
      const ids = (it.evidence_events as string[] | undefined) ?? [it.event_id, it.from_event, it.to_event].filter(Boolean) as string[]
      const text = it.text ?? (it.rule ? `${label(String(it.rule))}: ${String(it.from_agent)} → ${String(it.to_agent)} (${String(it.explanation)})`
        : it.event_type ? `${time(String(it.ts))} ${String(it.agent_id)} ${String(it.event_type)} ${String(it.resource ?? '')}`
          : it.agent_id ? `${String(it.agent_id)} · ${String(it.role ?? '')} · ${String(it.host_id)}` : '')
      return (
        <div key={i} className="stmt" style={{ margin: '0 -14px' }}>
          <span className={`kind ${it.label}`}>{it.label}</span>
          <span>{text}{it.order_uncertain ? <> <span className="chip amber">order uncertain</span></> : null}<EvidenceIds ids={ids} onPick={onPick} /></span>
        </div>
      )
    })}</>
  )
}

function ExplanationView({ r, onPick }: { r: Reconstruction; onPick: (id: string) => void }) {
  const ex = r.explanation
  if (!ex) return <Empty>This server does not provide a structured explanation.</Empty>
  return (
    <div className="grid">
      <div className="notice">Each line is labelled with how it is known. A resemblance to an attack pattern is not proof that an attack occurred.</div>
      <Q n={1} q="Incident summary"><ExplainRows items={[ex.incident_summary]} onPick={onPick} /></Q>
      <Q n={2} q="Suspected behaviour"><ExplainRows items={ex.suspected_behaviour} onPick={onPick} /></Q>
      <Q n={3} q="Agents involved"><ExplainRows items={ex.agents_involved} onPick={onPick} /></Q>
      <Q n={4} q="Event sequence"><ExplainRows items={ex.event_sequence} onPick={onPick} /></Q>
      <Q n={5} q="Key relationships"><ExplainRows items={ex.key_relationships} onPick={onPick} /></Q>
      <Q n={6} q="Supporting evidence"><ExplainRows items={ex.supporting_evidence} onPick={onPick} /></Q>
      <Q n={7} q="Alternative benign explanations"><ExplainRows items={ex.alternative_benign_explanations} onPick={onPick} /></Q>
      <Q n={8} q="Missing evidence"><ExplainRows items={ex.missing_evidence} onPick={onPick} /></Q>
      <Q n={9} q="Confidence and why">
        <div className="row"><span className={`chip ${ex.confidence.level === 'high' ? 'green' : ex.confidence.level === 'medium' ? 'amber' : ''}`}>{ex.confidence.level} confidence</span></div>
        <p className="muted" style={{ marginTop: 6 }}>{ex.confidence.text}</p>
      </Q>
      <Q n={10} q="Recommended investigation steps"><ExplainRows items={ex.recommended_investigation_steps} onPick={onPick} /></Q>
    </div>
  )
}

function StatementRow({ s, onPick }: { s: Reconstruction['statements'][number]; onPick: (id: string) => void }) {
  return (
    <div className="stmt" style={{ margin: '0 -14px' }}>
      <span className={`kind ${s.kind === 'link' ? s.evidence_class ?? 'inferred' : s.kind}`}>{s.kind === 'observed' ? 'observed fact' : s.kind === 'link' ? `${s.evidence_class ?? 'inferred'} link` : s.kind}</span>
      <span>{s.text}<EvidenceIds ids={s.evidence_events} onPick={onPick} /></span>
    </div>
  )
}

function Statements({ r, onPick }: { r: Reconstruction; onPick: (id: string) => void }) {
  return (
    <Panel title="Every statement, tagged by how it is known" pad={false}>
      {r.statements.map((s) => <StatementRow key={s.id} s={s} onPick={onPick} />)}
    </Panel>
  )
}

function AnalystView({ iid, onPick }: { iid: string; onPick: (id: string) => void }) {
  const { user } = useApp()
  const [a, setA] = useState<Analyst | null>(null)
  const { busy, error, run } = useAction()
  return (
    <div className="grid">
      <div className="notice">Analyst output is <b>untrusted</b>. It may only cite events and relationships that already exist in the reconstruction; output that cites anything else is rejected and replaced by the deterministic summary. It cannot take actions.</div>
      <div className="row">
        <button className="btn primary" type="button" disabled={busy || !can(user, 'analyst')} onClick={() => run(async () => setA(await api.post<Analyst>(`/incidents/${iid}/analyst`)))}><Bot size={14} />{busy ? 'Analysing…' : 'Run analyst'}</button>
        {!can(user, 'analyst') && <span className="faint">Requires the analyst role.</span>}
      </div>
      <ErrorNote error={error} />
      {a && (
        <>
          <div className="row">{a.experimental && <span className="chip amber" title="Optional language-model analyst; not used for detection">experimental</span>}<span className="chip">{a.provider}</span><span className="chip">{a.status === 'model' ? 'language model' : 'deterministic fallback'}</span>{a.rejected_reason && <span className="chip amber">model output rejected: {a.rejected_reason}</span>}</div>
          <Panel title="Summary"><p>{a.output.summary}</p><p className="muted" style={{ marginTop: 8 }}>{a.output.timeline_summary}</p></Panel>
          <Panel title="Connections" pad={false}>{a.output.connections.map((c) => <div className="stmt" key={c.relationship_id}><span className="kind inferred mono" style={{ textTransform: 'none' }}>{c.relationship_id.split(':')[0]}</span><span>{c.explanation}</span></div>)}</Panel>
          <div className="inv-cols">
            <Panel title="Investigation questions"><ul style={{ margin: 0, paddingLeft: 16 }}>{a.output.investigation_questions.map((q) => <li key={q}>{q}</li>)}</ul></Panel>
            <Panel title="Missing evidence"><ul style={{ margin: 0, paddingLeft: 16 }}>{a.output.missing_evidence.map((q) => <li key={q}>{q}</li>)}</ul><EvidenceIds ids={a.output.cited_event_ids} onPick={onPick} /></Panel>
          </div>
        </>
      )}
      {!a && <Empty>Run the analyst to get a plain-language explanation of this reconstruction.</Empty>}
    </div>
  )
}

function Response({ d, reload }: { d: IncidentDetail; reload: () => void }) {
  const { user } = useApp()
  const iid = d.incident.id
  const isAnalyst = can(user, 'analyst'), isAdmin = can(user, 'admin')
  const { busy, error, run } = useAction()
  const act = (fn: () => Promise<unknown>) => run(async () => { await fn(); reload() })
  const [assignee, setAssignee] = useState(d.incident.assignee ?? user.username)
  const [esc, setEsc] = useState<Severity>('critical')
  const [verification, setVerification] = useState('')
  const [wl, setWl] = useState(d.reconstruction.agents[0]?.workload_id ?? '')
  const [reason, setReason] = useState('')
  const [note, setNote] = useState('')
  const [restate, setRestate] = useState<Record<string, string>>({})
  const { data: history } = useFetch<StatusChange[]>(`/incidents/${iid}/history`)
  const next = TRANSITIONS[d.incident.status] ?? []

  return (
    <div className="grid">
      <ErrorNote error={error} />
      {!isAnalyst && <div className="notice">You have read-only access. Response actions need the analyst role.</div>}
      <div className="inv-cols">
        <div className="grid">
          <Panel title="Triage">
            <div className="grid">
              <div className="row">
                <span className="faint" style={{ width: 90 }}>Status</span>
                <span className="chip">{label(d.incident.status)}</span>
                {next.map((s) => (
                  <button key={s} type="button" className="btn sm" disabled={!isAnalyst || busy || (s === 'benign' && note.trim().length < 10)}
                    title={s === 'benign' ? 'Needs a reason of at least 10 characters' : undefined}
                    onClick={() => act(async () => { await api.post(`/incidents/${iid}/status`, { status: s, note }); setNote('') })}>
                    {s === 'benign' ? 'Mark benign / false positive' : s === 'reopened' ? 'Reopen' : s === 'investigating' ? 'Start investigating' : `Mark ${label(s)}`}</button>
                ))}
              </div>
              <div className="row">
                <span className="faint" style={{ width: 90 }}>Note</span>
                <input className="input" style={{ flex: 1 }} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Reason for the status change (required for benign)" aria-label="Status note" disabled={!isAnalyst} />
              </div>
              <div className="row">
                <span className="faint" style={{ width: 90 }}>Assign</span>
                <input className="input" value={assignee} onChange={(e) => setAssignee(e.target.value)} aria-label="Assignee" />
                <button className="btn sm" type="button" disabled={!isAnalyst || busy || !assignee} onClick={() => act(() => api.post(`/incidents/${iid}/assign`, { assignee }))}>Assign</button>
              </div>
              <div className="row">
                <span className="faint" style={{ width: 90 }}>Escalate</span>
                <select className="input" value={esc} onChange={(e) => setEsc(e.target.value as Severity)} aria-label="Escalate to">{LEVELS.map((l) => <option key={l}>{l}</option>)}</select>
                <button className="btn sm" type="button" disabled={!isAnalyst || busy} onClick={() => act(() => api.post(`/incidents/${iid}/escalate`, { severity: esc }))}>Escalate and notify</button>
                <button className="btn sm" type="button" disabled={!isAnalyst || busy} onClick={() => act(() => api.post(`/incidents/${iid}/notify`, {}))}>Re-notify all destinations</button>
              </div>
            </div>
          </Panel>
          <Panel title="Confirm as security incident (admin)">
            <div className="grid">
              <p className="faint">Only after independent verification outside Kausalyx (for example host forensics or the owning team). Describe what you checked.</p>
              <textarea className="input" rows={3} value={verification} onChange={(e) => setVerification(e.target.value)} placeholder="Verification performed (at least 20 characters)" aria-label="Verification" disabled={!isAdmin || d.incident.confirmed} />
              <div className="row">
                <button className="btn danger" type="button" disabled={!isAdmin || busy || verification.length < 20 || d.incident.confirmed} onClick={() => act(() => api.post(`/incidents/${iid}/confirm`, { verification }))}>{d.incident.confirmed ? 'Confirmed' : 'Confirm incident'}</button>
                {!isAdmin && <span className="faint">Requires the admin role.</span>}
              </div>
            </div>
          </Panel>
          <Panel title="Request isolation">
            <div className="grid">
              <p className="faint">Isolation runs only through the configured adapter (<b>{d.workflow.containment ?? 'see configuration'}</b>), and only after a different administrator approves. It never touches arbitrary host processes.</p>
              <div className="row">
                <select className="input" value={wl} onChange={(e) => setWl(e.target.value)} aria-label="Workload">{d.reconstruction.agents.map((a) => <option key={a.workload_id} value={a.workload_id}>{a.workload_id} ({a.agent_id})</option>)}</select>
                <input className="input" style={{ flex: 1 }} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason" aria-label="Reason" />
                <button className="btn" type="button" disabled={!isAnalyst || busy || reason.length < 5} onClick={() => act(() => api.post(`/incidents/${iid}/isolation`, { workload_id: wl, reason }))}><ShieldOff size={14} />Request</button>
              </div>
              {d.isolation_requests.map((q) => (
                <div key={q.id} className="row" style={{ borderTop: '1px solid var(--line)', paddingTop: 8 }}>
                  <span className="mono">{q.workload_id}</span>
                  <span className={`chip ${q.status === 'executed' ? 'green' : q.status === 'pending' ? 'amber' : ''}`}>{q.status}</span>
                  <span className="faint">by {q.requested_by} · {epoch(q.requested_at)}{q.decided_by ? ` · decided by ${q.decided_by}` : ''}</span>
                  {q.status === 'pending' && isAdmin && q.requested_by !== user.username && (
                    <>
                      <input className="input" value={restate[q.id] ?? ''} onChange={(e) => setRestate({ ...restate, [q.id]: e.target.value })} placeholder="Type the workload id to approve" aria-label="Restate workload id" />
                      <button className="btn sm danger" type="button" disabled={busy || restate[q.id] !== q.workload_id} onClick={() => act(() => api.post(`/isolation/${q.id}/decision`, { approve: true, workload_id: restate[q.id] }))}>Approve</button>
                      <button className="btn sm" type="button" disabled={busy} onClick={() => act(() => api.post(`/isolation/${q.id}/decision`, { approve: false }))}>Reject</button>
                    </>
                  )}
                  {q.status === 'pending' && q.requested_by === user.username && <span className="faint">needs a second person</span>}
                  {q.result && <div className="faint" style={{ width: '100%' }}>{q.result}</div>}
                </div>
              ))}
            </div>
          </Panel>
        </div>
        <div className="grid">
          <Panel title="Notifications" pad={false}>
            {d.notifications.length === 0 && <Empty>No notifications sent.</Empty>}
            {d.notifications.map((n) => (
              <div key={n.id} className="stmt" style={{ gridTemplateColumns: '80px 1fr' }}>
                <span className={`chip ${n.status === 'delivered' || n.status === 'stored' ? 'green' : n.status === 'failed' ? 'red' : ''}`}>{n.status}</span>
                <span>{n.channel} → <span className="mono">{n.destination}</span> ({n.audience})<div className="faint">{epoch(n.created_at)} · {n.provider_response}</div></span>
              </div>
            ))}
          </Panel>
          <Panel title="Status history" pad={false}>
            {!history?.length && <Empty>No status changes yet.</Empty>}
            {history?.map((h, i) => (
              <div key={i} className="stmt" style={{ gridTemplateColumns: '110px 1fr' }}>
                <span className="faint mono">{epoch(h.at)}</span>
                <span><b>{h.actor}</b> {h.from_status ? label(h.from_status) : '—'} → {label(h.to_status)}{h.note ? <span className="faint"> · {h.note}</span> : null}</span>
              </div>
            ))}
          </Panel>
          <Panel title="Audit trail" pad={false}>
            {d.audit.map((a) => (
              <div key={a.seq} className="stmt" style={{ gridTemplateColumns: '110px 1fr' }}>
                <span className="faint mono">{epoch(a.ts)}</span>
                <span><b>{a.actor}</b> {label(a.action)}{a.detail ? <span className="faint"> · {a.detail}</span> : null}</span>
              </div>
            ))}
          </Panel>
        </div>
      </div>
    </div>
  )
}
