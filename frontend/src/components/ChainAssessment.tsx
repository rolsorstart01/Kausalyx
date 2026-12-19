import { Link } from 'react-router-dom'
import type { ChainStatus, Reconstruction } from '../api'
import { EvidenceIds } from './ui'

/** Manager-readable answer to: how sure are we, why is it suspicious, what is missing, what can we safely do. */
const STATUS: Record<ChainStatus, { label: string; tone: string; text: string }> = {
  confirmed_observed: { label: 'Chain observed', tone: 'red', text: 'Several agents, linked by recorded hand-offs, completed three or more stages of an attack chain.' },
  partially_observed: { label: 'Chain partly observed', tone: 'amber', text: 'Agents are linked by recorded hand-offs, but fewer stages were seen. The missing stages are listed, not assumed.' },
  inferred: { label: 'Link inferred', tone: 'amber', text: 'The agents are connected only by timing or shared resources, not by a recorded hand-off.' },
  unverified_hypothesis: { label: 'Unverified', tone: '', text: 'No cross-agent link was recorded. Treat this as a hypothesis to check.' },
}

// impact indicators arrive as "<event id>: <text>"
const split = (s: string) => { const i = s.indexOf(': '); return i < 0 ? { id: '', text: s } : { id: s.slice(0, i), text: s.slice(i + 2) } }

export function ChainAssessment({ recon, iid, onPickEvent }: { recon: Reconstruction; iid: string; onPickEvent: (id: string) => void }) {
  const st = STATUS[recon.chain_status ?? 'unverified_hypothesis']
  const impact = (recon.impact_indicators ?? []).map(split)
  const gaps = recon.unobserved ?? []
  return (
    <section className="panel chain" aria-label="Chain assessment">
      <div className="chain-col">
        <div className="row"><span className={`chip ${st.tone}`}>{st.label}</span><span className="faint">stages seen: {recon.stages.join(' → ') || 'none'}</span></div>
        <p>{st.text}</p>
        {(recon.engine_notes ?? []).map((n) => <p key={n} className="faint">{n}</p>)}
      </div>
      <div className="chain-col">
        <h3>Why it is suspicious</h3>
        {impact.length === 0 ? <p className="faint">No impact indicator (egress, policy breach, misused credential) was recorded.</p> : (
          <ul>{impact.slice(0, 5).map((i) => <li key={i.id + i.text}>{i.text}{i.id && <EvidenceIds ids={[i.id]} onPick={onPickEvent} />}</li>)}</ul>
        )}
      </div>
      <div className="chain-col">
        <h3>Not observed</h3>
        {gaps.length === 0 ? <p className="faint">No gaps between the observed stages.</p> : <ul>{gaps.map((g) => <li key={g}>{g}</li>)}</ul>}
      </div>
      <div className="chain-col">
        <h3>Safe next steps</h3>
        <ul>{recon.next_steps.slice(0, 3).map((n) => <li key={n}>{n}</li>)}</ul>
        <Link className="btn sm" to={`/incidents/${iid}`}>Open investigation (isolation needs two approvals)</Link>
      </div>
    </section>
  )
}
