import { useEffect } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { FileSearch } from 'lucide-react'
import { label, type Graph, type IncidentDetail } from '../api'
import { useAllIncidents, useFetch } from '../hooks'
import { ClassChip, Empty, ErrorNote, SevChip, SimChip } from '../components/ui'
import { IncidentGraph } from '../components/IncidentGraph'
import { ChainAssessment } from '../components/ChainAssessment'

export function GraphPage() {
  const { iid } = useParams()
  const nav = useNavigate()
  const { data: list } = useAllIncidents()
  useEffect(() => { if (!iid && list?.[0]) nav(`/graph/${list[0].id}`, { replace: true }) }, [iid, list, nav])
  const { data: graph, error } = useFetch<Graph>(iid ? `/incidents/${iid}/graph` : null)
  const { data: detail } = useFetch<IncidentDetail>(iid ? `/incidents/${iid}` : null)
  const inc = detail?.incident
  // the graph owns selection; clicking an evidence id here selects that event's node there
  const pickEvent = (id: string) => document.querySelector(`[data-event="${CSS.escape(id)}"]`)?.dispatchEvent(new MouseEvent('click', { bubbles: true }))

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Incident Graph</h1>
          <p>Each lane is one agent. Events sit on their own timeline; links between lanes are the cross-agent relationships Kausalyx found, each backed by evidence events.</p>
        </div>
        <div className="actions">
          {list && list.length > 0 && (
            <select className="input" value={iid ?? ''} onChange={(e) => nav(`/graph/${e.target.value}`)} aria-label="Incident">
              {list.map((i) => <option key={i.id} value={i.id}>{i.id} · {label(i.classification)}</option>)}
            </select>
          )}
          {iid && <Link className="btn" to={`/incidents/${iid}`}><FileSearch size={14} />Investigate</Link>}
        </div>
      </header>
      <ErrorNote error={error} />
      {list?.length === 0 && <Empty>No incidents yet. Run the synthetic demo from the Command Centre.</Empty>}
      {inc && (
        <div className="row">
          <span className="mono">{inc.id}</span><ClassChip c={inc.classification} /><SevChip sev={inc.severity} />{inc.simulated && <SimChip />}
          <span className="muted">{inc.agents.length} agents · {inc.events} events · score {inc.score.toFixed(2)}</span>
        </div>
      )}
      {detail && iid && <ChainAssessment recon={detail.reconstruction} iid={iid} onPickEvent={pickEvent} />}
      {graph && detail && <IncidentGraph key={iid} graph={graph} recon={detail.reconstruction} />}
    </div>
  )
}
