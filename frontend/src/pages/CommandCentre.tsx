import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Play } from 'lucide-react'
import { ago, api, dateTime, label, LADDER, type Overview } from '../api'
import { can, useAction, useApp, useFetch } from '../hooks'
import { ClassChip, Empty, ErrorNote, Panel, SevChip, SimChip } from '../components/ui'

export function CommandCentre() {
  const { user } = useApp()
  const { data: o, error } = useFetch<Overview>('/overview')
  const { data: scenarios } = useFetch<string[]>('/demo/scenarios')
  if (!o) return <div className="page"><ErrorNote error={error} /></div>
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Command Centre</h1>
          <p>Cross-agent activity, correlated into incidents. Single events stay quiet; chains get surfaced.</p>
        </div>
      </header>

      <div className="kpis">
        <Kpi v={o.agents} t="Agents reporting" />
        <Kpi v={o.events.toLocaleString()} t="Events stored" s={o.time_range[1] ? `latest ${ago(o.time_range[1])}` : undefined} />
        <Kpi v={o.conventional_alerts} t="Single-event alerts" s="severity high or above" />
        <Kpi v={o.open_incidents} t="Open incidents" s="correlated by Kausalyx" />
        <Kpi v={o.ingest.rejected ?? 0} t="Rejected at ingest" s={`${o.ingest.duplicate ?? 0} duplicates dropped`} />
      </div>

      {o.demo.result || o.demo.running ? <DemoResult o={o} /> : null}

      <div className="cc">
        <Panel title="Incidents" right={<Link className="btn sm" to="/graph">Open graph <ArrowRight size={14} /></Link>} pad={false}>
          {o.incidents.length === 0 && <Empty>No correlated incidents. Run the demo scenario to see one form.</Empty>}
          {o.incidents.map((i) => (
            <Link key={i.id} to={`/incidents/${i.id}`} className="inc-card">
              <span className="mono">{i.id}</span>
              <span className="row"><ClassChip c={i.classification} /><SevChip sev={i.severity} />{i.simulated && <SimChip />}</span>
              <span className="muted">{label(i.status)}</span>
              <span className="meta">
                {i.agents.length} agents · {i.events} events · score {i.score.toFixed(2)} · first seen {dateTime(i.first_event_ts)}
                {i.assignee ? ` · ${i.assignee}` : ''}
              </span>
            </Link>
          ))}
        </Panel>

        <div className="grid">
          {can(user, 'analyst') && scenarios && <DemoRunner scenarios={scenarios} running={o.demo.running} isAdmin={user.role === 'admin'} />}
          <Panel title="Escalation ladder" pad={false}>
            <div className="ladder">
              {LADDER.map((c, n) => (
                <div className="ladder-row" key={c}>
                  <span className="step">{n + 1}</span>
                  <ClassChip c={c} />
                  <span className="n">{o.ladder[c] ?? 0}</span>
                </div>
              ))}
            </div>
            <p className="faint panel-body">Levels 4 and 5 are only set by an administrator after independent verification.</p>
          </Panel>
          <Panel title="Recent notifications" pad={false}>
            {o.notifications.length === 0 && <Empty>None yet.</Empty>}
            <table className="data"><tbody>
              {o.notifications.map((n) => (
                <tr key={n.id}>
                  <td className="mono">{n.incident_id}</td>
                  <td>{n.channel}</td>
                  <td><span className={`chip ${n.status === 'delivered' || n.status === 'stored' ? 'green' : n.status === 'failed' ? 'red' : ''}`}>{n.status}</span></td>
                </tr>
              ))}
            </tbody></table>
          </Panel>
        </div>
      </div>
    </div>
  )
}

function Kpi({ v, t, s }: { v: number | string; t: string; s?: string }) {
  return <div className="kpi"><div className="s">{t}</div><div className="v">{v}</div>{s && <div className="s">{s}</div>}</div>
}

function DemoRunner({ scenarios, running, isAdmin }: { scenarios: string[]; running: boolean; isAdmin: boolean }) {
  const [scenario, setScenario] = useState('coordinated_relay_file')
  const [speed, setSpeed] = useState(120)
  const [reset, setReset] = useState(isAdmin)
  const { busy, error, run } = useAction()
  return (
    <Panel title="Synthetic demo" right={<SimChip />}>
      <div className="grid">
        <p className="muted">Streams a simulated 30-minute fleet recording. Nothing touches a real system.</p>
        <label className="field">Scenario
          <select className="input" value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {scenarios.map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </select>
        </label>
        <label className="field">Playback speed ({speed}x)
          <input type="range" min={10} max={600} step={10} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} />
        </label>
        <label className="row muted"><input type="checkbox" checked={reset} disabled={!isAdmin} onChange={(e) => setReset(e.target.checked)} />Clear the event store first (admin)</label>
        <ErrorNote error={error} />
        <button className="btn primary" type="button" disabled={busy || running}
          onClick={() => run(() => api.post('/demo/run', { scenario, speed, seed: Math.floor(Math.random() * 10000), reset }))}>
          <Play size={14} />{running ? 'Running…' : 'Run scenario'}
        </button>
      </div>
    </Panel>
  )
}

function DemoResult({ o }: { o: Overview }) {
  const d = o.demo
  const r = d.result
  return (
    <Panel title={<>Demo: {label(d.scenario ?? '')}</>} right={<SimChip />} pad={false}>
      {d.running && <div className="panel-body muted">Streaming {d.sent ?? 0} / {d.total ?? 0} events… {d.description}</div>}
      {r && (
        <div className="compare">
          <div>
            <h3>Conventional single-event rules</h3>
            <div className="big">{r.conventional_alerts_on_injected} alerts</div>
            <p className="muted">on the {r.injected_events} injected events. The highest single-event severity was <b>{r.max_single_event_severity}</b>, below the alert threshold.</p>
          </div>
          <div>
            <h3>Kausalyx cross-agent correlation</h3>
            <div className="big">{r.kausalyx_incidents.length ? `${r.kausalyx_incidents.length} incident` : 'No incident'}</div>
            <p className="muted">
              Expected: {label(r.expected)}.{' '}
              {r.kausalyx_incidents.map((id) => <Link key={id} className="mono" to={`/incidents/${id}`}>{id} </Link>)}
            </p>
          </div>
        </div>
      )}
    </Panel>
  )
}
