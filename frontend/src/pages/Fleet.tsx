import { Link, useNavigate } from 'react-router-dom'
import { ago, type Agent } from '../api'
import { useFetch } from '../hooks'
import { Empty, ErrorNote, IntegrityChip, Panel, SimChip } from '../components/ui'

type Collector = {
  instance: string; source?: string; host_id?: string; status: 'reporting' | 'stale' | 'silent'
  age_s: number | null; missing_events: number; integrity?: string; capabilities?: Record<string, string>
  heartbeat_age_s?: number | null; queue_depth?: number | null; delivery_failures?: number | null
  reconnect_state?: 'delivering' | 'retrying' | 'unknown'; version?: string | null; platform?: string | null
  still_missing_events?: number
}

const STATUS_TONE = { reporting: 'green', stale: 'amber', silent: 'red' } as const

function Collectors() {
  const { data, error } = useFetch<Collector[]>('/collectors')
  return (
    <Panel title="Collectors" pad={false}>
      <ErrorNote error={error} />
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>Collector</th><th>Status</th><th>Last report</th><th>Heartbeat</th><th>Delivery</th><th>Lost events</th><th>Signature</th><th>Cannot see</th></tr></thead>
          <tbody>
            {data?.map((c) => {
              const blind = Object.entries(c.capabilities ?? {}).filter(([, v]) => v.startsWith('not observed')).map(([k]) => k)
              return (
                <tr key={c.instance}>
                  <td className="mono">{c.instance}</td>
                  <td><span className={`chip ${STATUS_TONE[c.status]}`}>{c.status}</span></td>
                  <td className="muted">{c.age_s == null ? '—' : `${Math.round(c.age_s)}s ago`}</td>
                  <td className="muted">{c.heartbeat_age_s == null ? <span title="No heartbeat received">—</span> : `${Math.round(c.heartbeat_age_s)}s ago`}{c.version && <div className="faint">v{c.version}{c.platform ? ` · ${c.platform}` : ''}</div>}</td>
                  <td>{c.reconnect_state && c.reconnect_state !== 'unknown'
                    ? <span className={`chip ${c.reconnect_state === 'delivering' ? 'green' : 'amber'}`}>{c.reconnect_state}</span> : <span className="faint" title="Delivery state not reported">—</span>}
                    {c.queue_depth != null && <div className="faint">queue {c.queue_depth} · {c.delivery_failures ?? 0} failed posts</div>}</td>
                  <td>{c.missing_events ? <span className="chip amber">{c.missing_events}</span> : <span className="faint">0</span>}</td>
                  <td>{c.integrity ? <IntegrityChip v={c.integrity} /> : '—'}</td>
                  <td className="muted">{c.capabilities ? (blind.join(', ') || 'nothing declared') : 'no capability manifest sent'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {data?.length === 0 && <Empty>No collector has reported since the server started.</Empty>}
      </div>
    </Panel>
  )
}

export function Fleet() {
  const { data, error } = useFetch<Agent[]>('/agents')
  const nav = useNavigate()
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Agent Fleet</h1>
          <p>Every agent that has reported telemetry, where it runs, and whether it appears in an incident. Roles and models come from collector metadata, not from the agents' own claims.</p>
        </div>
      </header>
      <ErrorNote error={error} />
      <Panel pad={false}>
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Agent</th><th>Role</th><th>Model</th><th>Sandbox</th><th>Host</th><th>Events</th><th>Notable</th><th>Last seen</th><th>Source</th><th>Incidents</th></tr></thead>
            <tbody>
              {data?.map((a) => (
                <tr key={a.agent_id} className="click" onClick={() => nav(`/events?agent=${encodeURIComponent(a.agent_id)}`)}>
                  <td className="mono">{a.agent_id} {a.isolated && <span className="chip red">isolated</span>}</td>
                  <td>{a.role ?? '—'}</td>
                  <td className="muted">{a.model ?? '—'}</td>
                  <td className="mono">{a.sandbox_id}</td>
                  <td className="mono">{a.host_id}</td>
                  <td>{a.events}</td>
                  <td>{a.notable_events}</td>
                  <td className="muted">{ago(a.last_seen)}</td>
                  <td><span className="row"><span className="mono">{a.source}</span>{a.simulated && <SimChip />}</span></td>
                  <td>{a.incidents.length ? a.incidents.map((i) => (
                    <Link key={i} to={`/incidents/${i}`} className="chip amber" onClick={(e) => e.stopPropagation()}>{i}</Link>
                  )) : <span className="faint">none</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {data?.length === 0 && <Empty>No agents have reported yet.</Empty>}
        </div>
      </Panel>
      <Collectors />
    </div>
  )
}
