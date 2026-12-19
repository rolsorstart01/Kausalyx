import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Pause, Play } from 'lucide-react'
import { LEVELS, time, type EventRow, type Severity } from '../api'
import { useApp, useFetch } from '../hooks'
import { Empty, ErrorNote, IntegrityChip, Panel, SevChip } from '../components/ui'

const CATEGORIES = ['process', 'file', 'network', 'dns', 'permission', 'container', 'resource', 'tool', 'auth', 'policy', 'collector']

export function Stream() {
  const [params, setParams] = useSearchParams()
  const agent = params.get('agent') ?? ''
  const category = params.get('category') ?? ''
  const minSev = params.get('min_severity') ?? ''
  const notable = params.get('notable') ?? ''
  const q = params.get('q') ?? ''
  const [paused, setPaused] = useState(false)
  const [selected, setSelected] = useState<EventRow | null>(null)
  const [fresh, setFresh] = useState<EventRow[]>([])
  const { subscribe } = useApp()

  const qs = new URLSearchParams(Object.entries({ agent, category, min_severity: minSev, notable, q }).filter(([, v]) => v)).toString()
  const { data, error } = useFetch<EventRow[]>(`/events?limit=300${qs ? `&${qs}` : ''}`)
  useEffect(() => setFresh([]), [data])

  const matches = useMemo(() => (e: EventRow) =>
    (!agent || e.agent_id === agent) && (!category || e.category === category) &&
    (!minSev || LEVELS.indexOf(e.severity) >= LEVELS.indexOf(minSev as Severity)) &&
    (!notable || String(e.notable) === notable) && (!q || JSON.stringify(e).includes(q)), [agent, category, minSev, notable, q])

  useEffect(() => subscribe((m) => {
    if (m.type === 'event' && !paused && matches(m.event)) setFresh((f) => [m.event, ...f].slice(0, 300))
    if (m.type === 'reset') setFresh([])
  }), [subscribe, paused, matches])

  const rows = [...fresh, ...(data ?? [])].slice(0, 400)
  const set = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); setParams(p) }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Live Event Stream</h1>
          <p>Normalised telemetry as it is ingested. The amber rail marks events the engine considers notable; most notable events are routine on their own.</p>
        </div>
        <div className="actions">
          <button className="btn" type="button" onClick={() => setPaused((p) => !p)}>{paused ? <><Play size={14} />Resume</> : <><Pause size={14} />Pause</>}</button>
        </div>
      </header>
      <ErrorNote error={error} />
      <div className="inv-cols">
        <Panel pad={false}>
          <div className="filters">
            <input className="input" placeholder="Agent id" value={agent} onChange={(e) => set('agent', e.target.value)} aria-label="Filter by agent" />
            <select className="input" value={category} onChange={(e) => set('category', e.target.value)} aria-label="Category">
              <option value="">All categories</option>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
            <select className="input" value={minSev} onChange={(e) => set('min_severity', e.target.value)} aria-label="Minimum severity">
              <option value="">Any severity</option>{LEVELS.map((l) => <option key={l} value={l}>≥ {l}</option>)}
            </select>
            <select className="input" value={notable} onChange={(e) => set('notable', e.target.value)} aria-label="Notable">
              <option value="">All events</option><option value="true">Notable only</option><option value="false">Routine only</option>
            </select>
            <input className="input" placeholder="Search text" value={q} onChange={(e) => set('q', e.target.value)} aria-label="Search" />
          </div>
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Time</th><th>Agent</th><th>Type</th><th>Resource</th><th>Policy</th><th>Severity</th><th>Anomaly</th><th>Incident</th></tr></thead>
              <tbody>
                {rows.map((e) => (
                  <tr key={e.event_id} className={`click ${e.notable ? 'notable' : ''}`} onClick={() => setSelected(e)}>
                    <td className="mono">{time(e.timestamp)}</td>
                    <td className="mono">{e.agent_id}</td>
                    <td>{e.event_type}</td>
                    <td className="mono" style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{e.resource}</td>
                    <td className={e.expected_policy === 'deny' ? 'err' : 'muted'}>{e.expected_policy}</td>
                    <td><SevChip sev={e.severity} /></td>
                    <td className="mono">{e.anomaly.toFixed(2)}</td>
                    <td>{e.incident_id ? <Link className="chip amber" to={`/incidents/${e.incident_id}`} onClick={(x) => x.stopPropagation()}>{e.incident_id}</Link> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {rows.length === 0 && <Empty>No events match these filters.</Empty>}
          </div>
        </Panel>
        <EventInspector ev={selected} />
      </div>
    </div>
  )
}

export function EventInspector({ ev }: { ev: EventRow | null }) {
  if (!ev) return <Panel title="Event"><p className="faint">Select an event to see every field, including integrity and collector metadata.</p></Panel>
  return (
    <Panel title={<span className="mono">{ev.event_id}</span>}>
      <dl className="kv">
        <dt>Observed</dt><dd>{ev.observed}</dd>
        <dt>Timestamp</dt><dd className="mono">{ev.timestamp}</dd>
        <dt>Agent</dt><dd className="mono">{ev.agent_id}</dd>
        <dt>Workload</dt><dd className="mono">{ev.workload_id}</dd>
        <dt>Sandbox / host</dt><dd className="mono">{ev.sandbox_id} / {ev.host_id}</dd>
        <dt>Category</dt><dd>{ev.category} · {ev.event_type} · {ev.action}</dd>
        <dt>Resource</dt><dd className="mono">{ev.resource}</dd>
        <dt>Policy</dt><dd>{ev.expected_policy}</dd>
        <dt>Integrity</dt><dd><IntegrityChip v={ev.integrity} /> {ev.simulated && <span className="chip">simulated</span>}</dd>
        <dt>Source</dt><dd className="mono">{ev.source}</dd>
        <dt>Severity</dt><dd><SevChip sev={ev.severity} /></dd>
        <dt>Anomaly</dt><dd>{ev.anomaly.toFixed(3)} percentile · stage {ev.stage}{ev.novel_for_role ? ' · new for this role' : ''}</dd>
        <dt>Findings</dt><dd>{ev.findings.length ? ev.findings.map((f) => <div key={f.kind}>{f.kind}: {f.detail}</div>) : <span className="faint">none</span>}</dd>
        <dt>Metadata</dt><dd><pre className="mono" style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{JSON.stringify(ev.metadata, null, 2)}</pre></dd>
      </dl>
    </Panel>
  )
}
