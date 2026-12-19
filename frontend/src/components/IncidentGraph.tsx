import { useMemo, useState } from 'react'
import { Crosshair, Expand, ZoomIn, ZoomOut } from 'lucide-react'
import { api, label, time, type EventRow, type Graph, type GraphEdge, type GraphNode, type Reconstruction } from '../api'
import { EvidenceIds, SevChip } from './ui'

/** Swimlane layout: one lane per agent, events placed by time; shared resources sit in a bottom lane.
 *  Structural edges (agent ran in sandbox, sandbox hosted on host, ...) are drawn as lane labels instead of lines. */
const STRUCTURAL = new Set(['performed', 'ran_in', 'hosted_on', 'member_of', 'next_by_agent'])
const LEFT = 200, LANE_H = 86, RES_H = 120, TOP = 34, MIN_GAP = 40, R = 9

type Basis = 'all' | 'observed' | 'inferred'
interface Pos { x: number; y: number }

export function IncidentGraph({ graph, recon }: { graph: Graph; recon: Reconstruction }) {
  const agents = recon.agents
  const [hidden, setHidden] = useState<Set<string>>(new Set())
  const [basis, setBasis] = useState<Basis>('all')
  const [zoom, setZoom] = useState(1)
  const [sel, setSel] = useState<{ node?: string; edge?: string }>({})
  const events = useMemo(() => graph.nodes.filter((n) => n.kind === 'event').sort((a, b) => (a.ts ?? '').localeCompare(b.ts ?? '')), [graph])
  const [upto, setUpto] = useState(events.length)
  const firstId = recon.first_suspicious_event ? `event:${recon.first_suspicious_event.event_id}` : null

  const visibleEvents = useMemo(() => new Set(events.slice(0, upto).filter((n) => !hidden.has(n.agent_id ?? '')).map((n) => n.id)), [events, upto, hidden])

  // ------------------------------------------------------------------ layout
  const layout = useMemo(() => {
    const pos = new Map<string, Pos>()
    const lanes = agents.map((a) => a.agent_id)
    const t0 = new Date(events[0]?.ts ?? 0).getTime()
    const t1 = new Date(events[events.length - 1]?.ts ?? 0).getTime()
    const width = Math.max(860, events.length * 64) * zoom
    const lastX = new Map<string, number>()
    for (const n of events) {
      const lane = Math.max(0, lanes.indexOf(n.agent_id ?? ''))
      let x = LEFT + 30 + ((new Date(n.ts ?? 0).getTime() - t0) / Math.max(1, t1 - t0)) * (width - 60)
      x = Math.max(x, (lastX.get(n.agent_id ?? '') ?? -Infinity) + MIN_GAP)
      lastX.set(n.agent_id ?? '', x)
      pos.set(n.id, { x, y: TOP + lane * LANE_H + LANE_H / 2 })
    }
    // shared entities: x = mean of the events that touch them, then pushed apart
    const resY = TOP + lanes.length * LANE_H + 34
    const shared = graph.nodes.filter((n) => ['resource', 'endpoint', 'credential'].includes(n.kind))
    const want = shared.map((n) => {
      const xs = graph.edges.filter((e) => e.target === n.id || e.source === n.id)
        .map((e) => pos.get(e.source === n.id ? e.target : e.source)?.x).filter((x): x is number => x !== undefined)
      return { n, x: xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : LEFT + 40 }
    }).sort((a, b) => a.x - b.x)
    const rowLast = [-Infinity, -Infinity]
    want.forEach(({ n, x }) => {
      const row = rowLast[0]! <= rowLast[1]! ? 0 : 1
      const px = Math.max(x, rowLast[row]! + 150)
      rowLast[row] = px
      pos.set(n.id, { x: px, y: resY + row * 44 })
    })
    const maxX = Math.max(width, ...[...pos.values()].map((p) => p.x + 90))
    return { pos, lanes, width: maxX + 40, height: resY + RES_H, resY }
  }, [agents, events, graph, zoom])

  const edges = graph.edges.filter((e) => !STRUCTURAL.has(e.relation) && (basis === 'all' || e.basis === basis))
  const isVisible = (id: string) => !id.startsWith('event:') || visibleEvents.has(id)
  const shownEdges = edges.filter((e) => isVisible(e.source) && isVisible(e.target) && layout.pos.has(e.source) && layout.pos.has(e.target))
  const sharedShown = graph.nodes.filter((n) => ['resource', 'endpoint', 'credential'].includes(n.kind) && shownEdges.some((e) => e.source === n.id || e.target === n.id))

  const neighbours = useMemo(() => {
    if (!sel.node && !sel.edge) return null
    const s = new Set<string>()
    if (sel.edge) { const e = graph.edges.find((x) => x.id === sel.edge); if (e) { s.add(e.source); s.add(e.target) } }
    if (sel.node) { s.add(sel.node); shownEdges.forEach((e) => { if (e.source === sel.node || e.target === sel.node) { s.add(e.source); s.add(e.target) } }) }
    return s
  }, [sel, shownEdges, graph.edges])
  const dim = (id: string) => (neighbours && !neighbours.has(id) ? 'g-dim' : '')

  const toggleAgent = (a: string) => setHidden((h) => { const n = new Set(h); if (n.has(a)) n.delete(a); else n.add(a); return n })
  const pickEvent = (eid: string) => setSel({ node: `event:${eid}` })

  return (
    <div className="panel">
      <div className="graph-tools">
        {agents.map((a) => (
          <button key={a.agent_id} type="button" className={`btn sm ${hidden.has(a.agent_id) ? '' : 'primary'}`} onClick={() => toggleAgent(a.agent_id)} aria-pressed={!hidden.has(a.agent_id)}>{a.agent_id}</button>
        ))}
        <select className="input" value={basis} onChange={(e) => setBasis(e.target.value as Basis)} aria-label="Relationship basis">
          <option value="all">Confirmed + inferred links</option><option value="observed">Observed links only</option><option value="inferred">Inferred links only</option>
        </select>
        <button className="btn sm" type="button" disabled={!firstId} onClick={() => { setUpto(events.length); if (firstId) setSel({ node: firstId }) }}><Crosshair size={14} />Earliest suspicious event</button>
        <button className="btn sm" type="button" onClick={() => setZoom((z) => Math.max(0.5, z / 1.3))} aria-label="Zoom out"><ZoomOut size={14} /></button>
        <button className="btn sm" type="button" onClick={() => setZoom((z) => Math.min(4, z * 1.3))} aria-label="Zoom in"><ZoomIn size={14} /></button>
        <div className="scrub">
          <span className="faint">Replay</span>
          <input type="range" min={1} max={events.length} value={upto} onChange={(e) => setUpto(Number(e.target.value))} aria-label="Timeline replay" />
          <span className="mono">{time(events[upto - 1]?.ts)}</span>
        </div>
      </div>
      <div className="graph-wrap">
        <div className="graph-canvas">
          <svg width={layout.width} height={layout.height} role="img" aria-label="Incident graph">
            <defs>
              <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="context-stroke" /></marker>
            </defs>
            {layout.lanes.map((a, i) => {
              const ag = agents[i]
              const y = TOP + i * LANE_H
              return (
                <g key={a} opacity={hidden.has(a) ? 0.25 : 1}>
                  <rect x={0} y={y} width={layout.width} height={LANE_H} fill={i % 2 ? '#0e1013' : '#0c0d0f'} />
                  <line x1={LEFT} x2={layout.width} y1={y + LANE_H / 2} y2={y + LANE_H / 2} stroke="#1c1f24" />
                  <text className="lane-label" x={14} y={y + 34}>{a}</text>
                  <text className="lane-sub" x={14} y={y + 50}>{ag?.role ?? ''} · {ag?.sandbox_id}</text>
                  <text className="lane-sub" x={14} y={y + 64}>{ag?.host_id} · {ag?.workload_id}</text>
                </g>
              )
            })}
            <rect x={0} y={layout.resY - 24} width={layout.width} height={RES_H} fill="#101215" />
            <text className="lane-label" x={14} y={layout.resY + 4}>Shared resources</text>
            <text className="lane-sub" x={14} y={layout.resY + 20}>files, endpoints, credentials</text>

            {shownEdges.map((e) => <EdgePath key={e.id} e={e} pos={layout.pos} selected={sel.edge === e.id} cls={dim(e.source) || dim(e.target)} onClick={() => setSel({ edge: e.id })} />)}

            {sharedShown.map((n) => {
              const p = layout.pos.get(n.id)!
              const w = 136
              return (
                <g key={n.id} className={`g-node ${dim(n.id)}`} onClick={() => setSel({ node: n.id })} tabIndex={0} role="button" aria-label={`${n.kind} ${n.label}`}
                  onKeyDown={(k) => k.key === 'Enter' && setSel({ node: n.id })}>
                  <rect x={p.x - w / 2} y={p.y - 13} width={w} height={26} rx={5} fill="#16181c" stroke={sel.node === n.id ? '#e5a13a' : '#3a3f47'} />
                  <text x={p.x} y={p.y + 4} textAnchor="middle">{n.kind[0]!.toUpperCase()} · {short(n.label, 17)}</text>
                </g>
              )
            })}
            {events.filter((n) => visibleEvents.has(n.id)).map((n) => {
              const p = layout.pos.get(n.id)!
              const violation = (n.findings ?? []).some((f) => f === 'policy_violation' || f === 'sandbox_boundary')
              return (
                <g key={n.id} className={`g-node ${dim(n.id)}`} onClick={() => setSel({ node: n.id })} tabIndex={0} role="button"
                  data-event={n.event_id}                  aria-label={`event ${n.label} by ${n.agent_id}`} onKeyDown={(k) => k.key === 'Enter' && setSel({ node: n.id })}>
                  {n.id === firstId && <circle cx={p.x} cy={p.y} r={R + 6} fill="none" stroke="#e5a13a" strokeDasharray="3 3" />}
                  <circle cx={p.x} cy={p.y} r={R} fill={sel.node === n.id ? '#e5a13a' : '#16181c'}
                    stroke={violation ? '#e5534b' : n.notable ? '#e5a13a' : '#6d727b'} strokeWidth={2} />
                  <text x={p.x} y={p.y + 24} textAnchor="middle">{short(n.label, 14)}</text>
                </g>
              )
            })}
          </svg>
        </div>
        <aside className="graph-side">
          <Inspector graph={graph} sel={sel} onSelect={setSel} onPickEvent={pickEvent} recon={recon} />
          <Legend />
        </aside>
      </div>
    </div>
  )
}

function EdgePath({ e, pos, selected, cls, onClick }: { e: GraphEdge; pos: Map<string, Pos>; selected: boolean; cls: string; onClick: () => void }) {
  const a = pos.get(e.source)!, b = pos.get(e.target)!
  const same = Math.abs(a.y - b.y) < 1
  const d = same
    ? `M${a.x + R} ${a.y} C${a.x + 20} ${a.y - 34}, ${b.x - 20} ${b.y - 34}, ${b.x - R} ${b.y}`
    : `M${a.x} ${a.y + (b.y > a.y ? R : -R)} C${a.x} ${(a.y + b.y) / 2}, ${b.x} ${(a.y + b.y) / 2}, ${b.x} ${b.y + (b.y > a.y ? -R - 3 : R + 3)}`
  return (
    <g className={cls}>
      <path d={d} className="g-edge hit" onClick={onClick} />
      <path d={d} className={`g-edge ${e.basis}`} markerEnd="url(#arr)" style={selected ? { stroke: '#e5a13a', strokeWidth: 2.2 } : undefined} pointerEvents="none" />
    </g>
  )
}

function Inspector({ graph, sel, onSelect, onPickEvent, recon }: {
  graph: Graph; sel: { node?: string; edge?: string }; onSelect: (s: { node?: string; edge?: string }) => void
  onPickEvent: (id: string) => void; recon: Reconstruction
}) {
  const [context, setContext] = useState<{ for: string; rows: EventRow[] } | null>(null)
  if (sel.edge) {
    const e = graph.edges.find((x) => x.id === sel.edge)
    const rid = (e as { relationship_id?: string } | undefined)?.relationship_id
    const rel = recon.relationships.find((r) => r.id === rid)
    if (!e) return null
    return (
      <div className="grid">
        <h3>Relationship</h3>
        <div className="row"><b>{label(e.relation)}</b><span className={`chip ${(e.evidence_class ?? e.basis) === 'observed' ? 'green' : ''}`}>{e.evidence_class ?? e.basis} link</span>
          {e.order_uncertain && <span className="chip amber" title="Within the tolerated clock skew between hosts">order uncertain</span>}</div>
        <dl className="kv">
          <dt>From</dt><dd className="mono">{e.source}</dd>
          <dt>To</dt><dd className="mono">{e.target}</dd>
          <dt>Confidence</dt><dd>{e.confidence.toFixed(2)}</dd>
          {(e.explanation || rel) && <><dt>Why</dt><dd>{e.explanation ?? String(rel?.evidence.detail ?? '')}</dd></>}
          {e.source_ts && <><dt>Times</dt><dd className="mono">{e.source_ts} → {e.target_ts}</dd></>}
          {rel && rel.evidence.dt_seconds !== undefined && <><dt>Time gap</dt><dd>{String(rel.evidence.dt_seconds)} s</dd></>}
          <dt>Uncertainty</dt><dd>{uncertainty(e, rel?.evidence)}</dd>
        </dl>
        <div><span className="faint">Evidence events</span><EvidenceIds ids={e.evidence_events} onPick={onPickEvent} /></div>
        {e.basis === 'inferred' && <p className="faint">Inferred from statistical similarity. It is not proof that one agent caused another's action.</p>}
        {e.evidence_class === 'correlated' && <p className="faint">Correlated: the shared value is observed, but it is common enough that the link may be coincidence.</p>}
      </div>
    )
  }
  const n = graph.nodes.find((x) => x.id === sel.node)
  if (!n) return <p className="faint">Select an event, resource or link. Solid lines are observed relationships; dashed lines are inferred.</p>
  const links = graph.edges.filter((e) => !STRUCTURAL.has(e.relation) && (e.source === n.id || e.target === n.id))
  const tl = recon.timeline.find((t) => `event:${t.event_id}` === n.id)
  const loadContext = async (node: GraphNode) => {
    const rows = await api.get<EventRow[]>(`/events?agent=${encodeURIComponent(node.agent_id ?? '')}&limit=1000`)
    const t = new Date(node.ts ?? 0).getTime()
    setContext({ for: node.id, rows: rows.filter((r) => Math.abs(new Date(r.timestamp).getTime() - t) < 300_000 && `event:${r.event_id}` !== node.id) })
  }
  return (
    <div className="grid">
      <h3>{n.kind}</h3>
      <div className="mono">{n.kind === 'event' ? n.event_id : n.label}</div>
      {n.kind === 'event' && (
        <>
          <dl className="kv">
            <dt>Agent</dt><dd className="mono">{n.agent_id}</dd>
            <dt>Time</dt><dd className="mono">{n.ts}</dd>
            <dt>Type</dt><dd>{n.label} ({n.category})</dd>
            <dt>Resource</dt><dd className="mono">{n.resource}</dd>
            <dt>Stage</dt><dd>{n.stage}</dd>
            <dt>Severity</dt><dd>{n.severity && <SevChip sev={n.severity} />}</dd>
            <dt>Anomaly</dt><dd>{n.anomaly?.toFixed(3)}</dd>
            <dt>Integrity</dt><dd>{n.integrity}{n.simulated ? ' · simulated' : ''}</dd>
          </dl>
          {tl && tl.why_notable.length > 0 && <div><span className="faint">Why it is notable</span><ul>{tl.why_notable.map((w) => <li key={w}>{w}</li>)}</ul></div>}
          <button className="btn sm" type="button" onClick={() => void loadContext(n)}><Expand size={14} />Expand: agent activity ±5 min</button>
          {context?.for === n.id && (
            <div><span className="faint">{context.rows.length} other events by this agent (not part of the incident unless linked)</span>
              <ul className="mono" style={{ paddingLeft: 16 }}>{context.rows.slice(0, 30).map((r) => <li key={r.event_id}>{time(r.timestamp)} {r.event_type} {short(r.resource, 26)}</li>)}</ul>
            </div>
          )}
        </>
      )}
      <div>
        <span className="faint">{links.length} relationship(s)</span>
        <ul style={{ paddingLeft: 16, margin: '4px 0' }}>
          {links.map((e) => (
            <li key={e.id}><button type="button" className="btn sm ghost" onClick={() => onSelect({ edge: e.id })}>{label(e.relation)} · {e.basis}</button></li>
          ))}
        </ul>
      </div>
    </div>
  )
}

function Legend() {
  return (
    <div className="legend">
      <h3>Legend</h3>
      <span><svg width="22" height="12"><line x1="0" x2="22" y1="6" y2="6" stroke="#8b9099" strokeWidth="1.6" /></svg>Observed relationship</span>
      <span><svg width="22" height="12"><line x1="0" x2="22" y1="6" y2="6" stroke="#7aa2d6" strokeDasharray="4 4" strokeWidth="1.6" /></svg>Inferred relationship</span>
      <span><svg width="22" height="14"><circle cx="11" cy="7" r="5" fill="none" stroke="#e5a13a" strokeWidth="2" /></svg>Notable event</span>
      <span><svg width="22" height="14"><circle cx="11" cy="7" r="5" fill="none" stroke="#e5534b" strokeWidth="2" /></svg>Observed policy violation</span>
      <span><svg width="22" height="18"><circle cx="11" cy="9" r="8" fill="none" stroke="#e5a13a" strokeDasharray="3 3" /></svg>Earliest suspicious event</span>
    </div>
  )
}

function uncertainty(e: GraphEdge, ev?: Record<string, unknown>): string {
  const sure = e.confidence >= 0.7 ? 'strong' : e.confidence >= 0.4 ? 'moderate' : 'weak'
  const parts = [`${sure} link (${e.confidence.toFixed(2)})`, e.basis === 'observed' ? 'both ends recorded' : 'statistical, not a recorded hand-off']
  if (ev?.shared_in_baseline) parts.push('this credential is normally shared, so its reuse means less')
  return parts.join('; ')
}

const short = (s: string, n: number) => (s.length > n ? `…${s.slice(-(n - 1))}` : s)
