import { useState, type FormEvent } from 'react'
import { api, epoch, type ConfigData, type Destination, type Role } from '../api'
import { can, useAction, useApp, useFetch } from '../hooks'
import { ErrorNote, Panel } from '../components/ui'

type Tab = 'sources' | 'policies' | 'rules' | 'windows' | 'notifications' | 'users' | 'audit' | 'account'
const TABS: [Tab, string][] = [
  ['sources', 'Event sources'], ['policies', 'Sandbox policies'], ['rules', 'Detection rules'], ['windows', 'Correlation windows'],
  ['notifications', 'Notification destinations'], ['users', 'User permissions'], ['audit', 'Audit log'], ['account', 'Your account'],
]

export function Config() {
  const { user } = useApp()
  const { data: cfg, error, reload } = useFetch<ConfigData>('/config')
  const [tab, setTab] = useState<Tab>('sources')
  const admin = can(user, 'admin')
  return (
    <div className="page">
      <header className="page-head">
        <div><h1>Configuration</h1><p>{admin ? 'Changes are written to the audit log and take effect immediately; policy and window changes re-run correlation over stored events.' : 'Read-only. Changes require the admin role.'}</p></div>
      </header>
      <ErrorNote error={error} />
      <div className="tabs" role="tablist">
        {TABS.filter(([t]) => admin || (t !== 'users' && t !== 'audit')).map(([t, l]) => <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{l}</button>)}
      </div>
      {cfg && tab === 'sources' && <Sources cfg={cfg} />}
      {cfg && tab === 'policies' && <JsonEditor title="Sandbox policies" path="/config/policies" value={cfg.policies} admin={admin} onSaved={reload}
        help="What each sandbox may read, write, reach and run. Events outside these lists become policy findings." />}
      {cfg && tab === 'rules' && <Rules cfg={cfg} />}
      {cfg && tab === 'windows' && <JsonEditor title="Correlation engine" path="/config/engine" value={cfg.engine} admin={admin} onSaved={reload}
        help="window_s: how far apart two events may be and still be linked (60–86400 s). min_edge: weakest link kept. suspect_score: score needed for a suspected incident." />}
      {cfg && tab === 'notifications' && <Destinations cfg={cfg} admin={admin} onSaved={reload} />}
      {admin && tab === 'users' && <Users self={user.username} />}
      {admin && tab === 'audit' && <Audit />}
      {tab === 'account' && <Account />}
    </div>
  )
}

function Sources({ cfg }: { cfg: ConfigData }) {
  return (
    <div className="grid">
      <Panel title="Collectors" pad={false}>
        <table className="data">
          <thead><tr><th>Source</th><th>Signing</th></tr></thead>
          <tbody>{cfg.sources.map((s) => <tr key={s.source}><td className="mono">{s.source}</td><td>{s.signing}</td></tr>)}</tbody>
        </table>
      </Panel>
      <Panel title="Runtime">
        <dl className="kv">
          <dt>Ingest token</dt><dd>{cfg.ingest_token_configured ? 'configured (KX_INGEST_TOKEN)' : 'not set: /api/ingest accepts only signed-in analysts'}</dd>
          <dt>Isolation adapter</dt><dd className="mono">{cfg.isolation_adapter}</dd>
          <dt>AI analyst</dt><dd>{cfg.analyst_model ?? 'none configured: the deterministic summary is used'}</dd>
          <dt>SMTP</dt><dd>{cfg.smtp_configured ? 'configured' : 'not configured: email notifications are recorded as not_configured, never as delivered'}</dd>
        </dl>
        <p className="faint" style={{ marginTop: 10 }}>Collector keys, tokens and passwords are read from environment variables and are never returned by the API.</p>
      </Panel>
    </div>
  )
}

function Rules({ cfg }: { cfg: ConfigData }) {
  return (
    <Panel title="Detection rules" pad={false}>
      <table className="data">
        <thead><tr><th>Rule</th><th>Layer</th><th>What it does</th></tr></thead>
        <tbody>{cfg.detection_rules.map((r) => <tr key={r.id}><td className="mono">{r.id}</td><td>{r.layer}</td><td>{r.description}</td></tr>)}</tbody>
      </table>
    </Panel>
  )
}

function JsonEditor({ title, path, value, admin, onSaved, help }: { title: string; path: string; value: unknown; admin: boolean; onSaved: () => void; help: string }) {
  const [text, setText] = useState(() => JSON.stringify(value, null, 2))
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    let body: unknown
    try { body = JSON.parse(text) } catch { throw new Error('Not valid JSON') }
    await api.put(path, body); setSaved(true); onSaved()
  })
  return (
    <Panel title={title} right={admin && <button className="btn sm primary" type="button" disabled={busy} onClick={() => void save()}>Save</button>}>
      <div className="grid">
        <p className="faint">{help}</p>
        <ErrorNote error={error} />
        {saved && !error && <p className="muted">Saved.</p>}
        <textarea className="input mono" rows={22} value={text} readOnly={!admin} onChange={(e) => { setText(e.target.value); setSaved(false) }} aria-label={title} spellCheck={false} />
      </div>
    </Panel>
  )
}

function Destinations({ cfg, admin, onSaved }: { cfg: ConfigData; admin: boolean; onSaved: () => void }) {
  const [rows, setRows] = useState<Destination[]>(cfg.destinations)
  const { busy, error, run } = useAction()
  const set = (i: number, patch: Partial<Destination>) => setRows((r) => r.map((d, j) => (j === i ? { ...d, ...patch } : d)))
  return (
    <Panel title="Notification destinations" right={admin && (
      <span className="row">
        <button className="btn sm" type="button" onClick={() => setRows((r) => [...r, { id: `dest-${r.length + 1}`, channel: 'webhook', target: 'https://', audience: 'engineer', min_severity: 'high', enabled: true }])}>Add</button>
        <button className="btn sm primary" type="button" disabled={busy} onClick={() => void run(async () => { await api.put('/config/destinations', rows); onSaved() })}>Save</button>
      </span>
    )} pad={false}>
      <ErrorNote error={error} />
      <table className="data">
        <thead><tr><th>Id</th><th>Channel</th><th>Target</th><th>Audience</th><th>Minimum severity</th><th>Enabled</th></tr></thead>
        <tbody>{rows.map((d, i) => (
          <tr key={i}>
            <td><input className="input mono" value={d.id} disabled={!admin} onChange={(e) => set(i, { id: e.target.value })} aria-label="Id" /></td>
            <td><select className="input" value={d.channel} disabled={!admin} onChange={(e) => set(i, { channel: e.target.value as Destination['channel'] })} aria-label="Channel"><option>inapp</option><option>email</option><option>webhook</option></select></td>
            <td><input className="input mono" value={d.target} disabled={!admin} onChange={(e) => set(i, { target: e.target.value })} aria-label="Target" /></td>
            <td><select className="input" value={d.audience} disabled={!admin} onChange={(e) => set(i, { audience: e.target.value as Destination['audience'] })} aria-label="Audience"><option value="engineer">engineer (technical)</option><option value="manager">manager (concise)</option></select></td>
            <td><select className="input" value={d.min_severity} disabled={!admin} onChange={(e) => set(i, { min_severity: e.target.value as Destination['min_severity'] })} aria-label="Minimum severity">{cfg.levels.map((l) => <option key={l}>{l}</option>)}</select></td>
            <td><input type="checkbox" checked={d.enabled} disabled={!admin} onChange={(e) => set(i, { enabled: e.target.checked })} aria-label="Enabled" /></td>
          </tr>
        ))}</tbody>
      </table>
    </Panel>
  )
}

interface UserRow { username: string; role: Role; email: string | null; created_at: number }
function Users({ self }: { self: string }) {
  const { data, reload } = useFetch<UserRow[]>('/users')
  const { busy, error, run } = useAction()
  const remove = (name: string) => {
    if (!window.confirm(`Permanently delete the account "${name}"? This cannot be undone. Audit log entries keep the user name.`)) return
    void run(async () => { await api.del(`/users/${encodeURIComponent(name)}`); reload() })
  }
  const [form, setForm] = useState({ username: '', role: 'viewer' as Role, password: '', email: '' })
  const add = (e: FormEvent) => { e.preventDefault(); void run(async () => { await api.post('/users', { ...form, email: form.email || null }); setForm({ username: '', role: 'viewer', password: '', email: '' }); reload() }) }
  return (
    <div className="grid">
      <ErrorNote error={error} />
      <Panel title="Users" pad={false}>
        <table className="data">
          <thead><tr><th>User</th><th>Role</th><th>Email</th><th>Created</th><th></th></tr></thead>
          <tbody>{data?.map((u) => (
            <tr key={u.username}>
              <td className="mono">{u.username}</td>
              <td><select className="input" value={u.role} disabled={busy || u.username === self} aria-label={`Role for ${u.username}`}
                onChange={(e) => void run(async () => { await api.put(`/users/${encodeURIComponent(u.username)}/role`, { role: e.target.value }); reload() })}>
                <option>viewer</option><option>analyst</option><option>admin</option></select></td>
              <td className="muted">{u.email ?? '—'}</td>
              <td className="muted">{epoch(u.created_at)}</td>
              <td>{u.username !== self && <button className="btn sm danger" type="button" disabled={busy} onClick={() => remove(u.username)}>Delete</button>}</td>
            </tr>
          ))}</tbody>
        </table>
      </Panel>
      <Panel title="Add user">
        <form className="filters" style={{ padding: 0, border: 0 }} onSubmit={add}>
          <input className="input" placeholder="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required aria-label="Username" />
          <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })} aria-label="Role"><option>viewer</option><option>analyst</option><option>admin</option></select>
          <input className="input" type="password" placeholder="password (10+ characters)" minLength={10} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required aria-label="Password" autoComplete="new-password" />
          <input className="input" type="email" placeholder="email (optional)" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} aria-label="Email" />
          <button className="btn primary" type="submit" disabled={busy}>Add</button>
        </form>
        <p className="faint">Viewers read; analysts triage, notify and request isolation; admins approve isolation, confirm incidents and change configuration.</p>
      </Panel>
    </div>
  )
}

function Account() {
  const { user, logout } = useApp()
  const { busy, error, run } = useAction()
  const [pw, setPw] = useState('')
  const download = () => void run(async () => {
    const text = await api.text('/auth/me/export')
    const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url; a.download = `kausalyx-account-${user.username}.json`; a.click()
    URL.revokeObjectURL(url)
  })
  const erase = (e: FormEvent) => {
    e.preventDefault()
    if (!window.confirm('Permanently delete your account? This cannot be undone.')) return
    void run(async () => { await api.post('/auth/me/delete', { password: pw }); logout() })
  }
  return (
    <div className="grid">
      <ErrorNote error={error} />
      <Panel title="Download your data">
        <p className="faint">A JSON file with your account details and the audit, status-change, assignment and isolation records that name you.</p>
        <button className="btn" type="button" disabled={busy} onClick={download}>Download my data</button>
      </Panel>
      <Panel title="Delete your account">
        <p className="faint">Removes your account, e-mail address and password hash, and clears incident assignments. Entries in the append-only audit log keep your user name as the security record of actions taken. The last admin account cannot be deleted.</p>
        <form className="filters" style={{ padding: 0, border: 0 }} onSubmit={erase}>
          <input className="input" type="password" placeholder="confirm with your password" value={pw} onChange={(e) => setPw(e.target.value)} required aria-label="Password" autoComplete="current-password" />
          <button className="btn danger" type="submit" disabled={busy || !pw}>Delete my account</button>
        </form>
      </Panel>
    </div>
  )
}

interface AuditRow { seq: number; ts: number; actor: string; action: string; target: string | null; detail: string | null }
function Audit() {
  const { data } = useFetch<{ chain_valid: boolean; broken_at: number | null; entries: AuditRow[] }>('/audit')
  if (!data) return null
  return (
    <Panel title="Audit log" right={<span className={`chip ${data.chain_valid ? 'green' : 'red'}`}>{data.chain_valid ? 'hash chain intact' : `chain broken at #${data.broken_at}`}</span>} pad={false}>
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>#</th><th>Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
          <tbody>{data.entries.map((a) => (
            <tr key={a.seq}><td className="mono">{a.seq}</td><td className="mono">{epoch(a.ts)}</td><td>{a.actor}</td><td>{a.action}</td><td className="mono">{a.target ?? ''}</td>
              <td className="mono faint" style={{ maxWidth: 420, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={a.detail ?? ''}>{a.detail ?? ''}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </Panel>
  )
}
