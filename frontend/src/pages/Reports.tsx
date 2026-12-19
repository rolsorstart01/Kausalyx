import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { api, label } from '../api'
import { useAllIncidents, useFetch } from '../hooks'
import { Empty, ErrorNote, Panel } from '../components/ui'

type Kind = 'technical' | 'executive'
type Rates = { precision: number; recall: number; false_positive_rate: number; tp: number; fp: number; fn: number; tn: number }
interface ModelInfo {
  training: { train_events: number; calibration_events: number; validation_events: number; threshold_selected: number; vocabulary: number } | null
  evaluation: {
    generated: string; data: string; runs_per_scenario: number; task: string; kausalyx: Rates
    conventional_baseline: Rates & { rule: string }; integrity: { tampered_runs: number; tampering_flagged: number }
    anomaly_model_test: { precision: number; recall: number; f1: number; threshold: number }
    latency: Record<string, number | string>
    scenarios: Record<string, { runs: number; expected: string; kausalyx_incident_rate: number; baseline_alert_on_injected_rate: number; classification_accuracy: number; correlation_recall_mean: number | null; detection_latency_event_s_median: number | null }>
  } | null
}

export function Reports() {
  const { data: list } = useAllIncidents()
  const [iid, setIid] = useState('')
  const [kind, setKind] = useState<Kind>('executive')
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const sel = iid || list?.[0]?.id || ''

  useEffect(() => {
    if (!sel) return
    let live = true
    api.text(`/incidents/${sel}/report?kind=${kind}`).then((t) => live && setText(t), (e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [sel, kind])

  const download = () => {
    if (!text) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }))
    a.download = `${sel}-${kind}.md`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Reports</h1>
          <p>The executive report is short and avoids jargon; the technical report carries every event, relationship and uncertainty. Both are generated from the same reconstruction.</p>
        </div>
      </header>
      <ErrorNote error={error} />
      {list?.length === 0 ? <Empty>No incidents to report on yet.</Empty> : (
        <Panel pad={false} title={
          <span className="row">
            <select className="input" value={sel} onChange={(e) => setIid(e.target.value)} aria-label="Incident">{list?.map((i) => <option key={i.id} value={i.id}>{i.id} · {label(i.classification)}</option>)}</select>
            <span className="tabs" role="tablist" style={{ border: 0 }}>
              {(['executive', 'technical'] as Kind[]).map((k) => <button key={k} type="button" role="tab" aria-selected={kind === k} className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>{label(k)}</button>)}
            </span>
          </span>
        } right={<button className="btn sm" type="button" onClick={download} disabled={!text}><Download size={14} />Download .md</button>}>
          <pre className="report">{text ?? 'Loading…'}</pre>
        </Panel>
      )}
      <Evaluation />
    </div>
  )
}

const pct = (x: number | null | undefined) => (x === null || x === undefined ? '—' : `${(x * 100).toFixed(1)}%`)

function Evaluation() {
  const { data, error } = useFetch<ModelInfo>('/model')
  const ev = data?.evaluation
  return (
    <Panel title="Detection evaluation">
      <ErrorNote error={error} />
      {!ev ? <p className="faint">No evaluation file found. Run <code>python -m kausalyx.evaluation</code> in <code>backend/</code>.</p> : (
        <div className="grid">
          <div className="notice">
            Measured on {ev.data} ({ev.runs_per_scenario} held-out runs per scenario, generated {ev.generated}). The simulator and detector were written by the same team, so these numbers show the method works on the scenarios it was designed for. They are not evidence of performance against real attackers.
          </div>
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Method</th><th>Precision</th><th>Recall</th><th>False positive rate</th><th>TP / FP / FN / TN</th></tr></thead>
              <tbody>
                <tr><td>Kausalyx cross-agent correlation</td><td>{pct(ev.kausalyx.precision)}</td><td>{pct(ev.kausalyx.recall)}</td><td>{pct(ev.kausalyx.false_positive_rate)}</td><td className="mono">{ev.kausalyx.tp} / {ev.kausalyx.fp} / {ev.kausalyx.fn} / {ev.kausalyx.tn}</td></tr>
                <tr><td>Single-event baseline<div className="faint">{ev.conventional_baseline.rule}</div></td><td>{pct(ev.conventional_baseline.precision)}</td><td>{pct(ev.conventional_baseline.recall)}</td><td>{pct(ev.conventional_baseline.false_positive_rate)}</td><td className="mono">{ev.conventional_baseline.tp} / {ev.conventional_baseline.fp} / {ev.conventional_baseline.fn} / {ev.conventional_baseline.tn}</td></tr>
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Scenario</th><th>Expected</th><th>Kausalyx incident rate</th><th>Baseline alert on injected</th><th>Ladder accuracy</th><th>Correlation recall</th><th>Median detection (event time)</th></tr></thead>
              <tbody>{Object.entries(ev.scenarios).map(([k, s]) => (
                <tr key={k}><td>{label(k)}</td><td className="muted">{label(s.expected)}</td><td>{pct(s.kausalyx_incident_rate)}</td><td>{pct(s.baseline_alert_on_injected_rate)}</td><td>{pct(s.classification_accuracy)}</td><td>{pct(s.correlation_recall_mean)}</td><td>{s.detection_latency_event_s_median === null ? '—' : `${Math.round(s.detection_latency_event_s_median)} s`}</td></tr>
              ))}</tbody>
            </table>
          </div>
          <dl className="kv">
            <dt>Anomaly model (test seeds)</dt><dd>precision {pct(ev.anomaly_model_test.precision)}, recall {pct(ev.anomaly_model_test.recall)}, F1 {ev.anomaly_model_test.f1.toFixed(3)} at threshold {ev.anomaly_model_test.threshold}</dd>
            {data.training && <><dt>Training data</dt><dd>{data.training.train_events.toLocaleString()} train, {data.training.calibration_events.toLocaleString()} calibration, {data.training.validation_events.toLocaleString()} validation events; vocabulary {data.training.vocabulary}</dd></>}
            <dt>Telemetry tampering</dt><dd>flagged in {ev.integrity.tampering_flagged} of {ev.integrity.tampered_runs} tampered runs</dd>
            <dt>Latency</dt><dd>ingest p50 {String(ev.latency.ingest_ms_p50)} ms, p99 {String(ev.latency.ingest_ms_p99)} ms; webhook notification p50 {String(ev.latency.webhook_notification_ms_p50)} ms ({String(ev.latency.note)})</dd>
          </dl>
        </div>
      )}
    </Panel>
  )
}
