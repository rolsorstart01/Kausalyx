import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { BrowserRouter, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { Activity, Bot, FileText, LayoutDashboard, LogOut, Network, Settings, ShieldAlert } from 'lucide-react'
import { api, connectLive, session, type LiveMessage, type Overview, type User } from './api'
import { Ctx, useApp } from './hooks'
import { Logo } from './components/Logo'
import { CommandCentre } from './pages/CommandCentre'
import { Fleet } from './pages/Fleet'
import { Stream } from './pages/Stream'
import { GraphPage } from './pages/GraphPage'
import { Investigation } from './pages/Investigation'
import { Reports } from './pages/Reports'
import { Config } from './pages/Config'
import { LegalLinks, LegalPage } from './pages/Legal'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [checked, setChecked] = useState(false)

  useEffect(() => {
    const out = () => setUser(null)
    window.addEventListener('kx:logout', out)
    if (session.token) api.get<User>('/auth/me').then(setUser, () => session.set(null)).finally(() => setChecked(true))
    else setChecked(true)
    return () => window.removeEventListener('kx:logout', out)
  }, [])

  // legal pages are public: readable before signing in
  if (location.pathname.startsWith('/legal/')) return <LegalPage path={location.pathname} />
  if (!checked) return null
  if (!user) return <Login onIn={setUser} />
  return <Shell user={user} onOut={() => { session.set(null); setUser(null) }} />
}

function Login({ onIn }: { onIn: (u: User) => void }) {
  const [username, setU] = useState('')
  const [password, setP] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null)
    try {
      const r = await api.post<{ token: string; user: User }>('/auth/login', { username, password })
      session.set(r.token); onIn(r.user)
    } catch (x) { setErr((x as Error).message) }
  }
  return (
    <main className="login">
      <form className="panel panel-body" onSubmit={submit}>
        <div className="brand"><Logo /><div><b>Kausalyx</b><small>Find the chain behind the signal.</small></div></div>
        <label className="field">Username<input className="input" autoComplete="username" value={username} onChange={(e) => setU(e.target.value)} required /></label>
        <label className="field">Password<input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setP(e.target.value)} required /></label>
        {err && <p className="err" role="alert">{err}</p>}
        <button className="btn primary" type="submit">Sign in</button>
        <p className="faint">First-run credentials are written to <code>initial-credentials.txt</code> next to the database (<code>backend/data/</code> by default) unless set through environment variables.</p>
        <LegalLinks />
      </form>
    </main>
  )
}

function Shell({ user, onOut }: { user: User; onOut: () => void }) {
  const [live, setLive] = useState(false)
  const [version, setVersion] = useState(0)
  const subs = useRef(new Set<(m: LiveMessage) => void>())
  const bump = useRef<number | null>(null)

  useEffect(() => connectLive((m) => {
    subs.current.forEach((fn) => fn(m))
    if (m.type !== 'event' && bump.current === null) {
      // coalesce bursts (a demo emits many updates) into one refetch per 600 ms
      bump.current = window.setTimeout(() => { bump.current = null; setVersion((v) => v + 1) }, 600)
    }
  }, setLive), [])

  const subscribe = useCallback((fn: (m: LiveMessage) => void) => {
    subs.current.add(fn)
    return () => { subs.current.delete(fn) }
  }, [])

  return (
    <Ctx.Provider value={{ user, live, version, subscribe, logout: onOut }}>
      <BrowserRouter>
        <div className="shell">
          <Side />
          <div className="main">
            <SimBanner />
            <Routes>
              <Route path="/" element={<CommandCentre />} />
              <Route path="/fleet" element={<Fleet />} />
              <Route path="/events" element={<Stream />} />
              <Route path="/graph" element={<GraphPage />} />
              <Route path="/graph/:iid" element={<GraphPage />} />
              <Route path="/incidents/:iid" element={<Investigation />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/config" element={<Config />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </div>
        </div>
      </BrowserRouter>
    </Ctx.Provider>
  )
}

function Side() {
  const { user, live, version, logout } = useApp()
  const [open, setOpen] = useState(0)
  useEffect(() => { api.get<Overview>('/overview').then((o) => setOpen(o.open_incidents), () => undefined) }, [version])
  const items = [
    { to: '/', icon: LayoutDashboard, text: 'Command Centre' },
    { to: '/fleet', icon: Bot, text: 'Agent Fleet' },
    { to: '/events', icon: Activity, text: 'Event Stream' },
    { to: '/graph', icon: Network, text: 'Incident Graph', count: open },
    { to: '/reports', icon: FileText, text: 'Reports' },
    { to: '/config', icon: Settings, text: 'Configuration' },
  ]
  return (
    <aside className="side">
      <div className="brand"><Logo /><div><b>Kausalyx</b><small>Incident reconstruction</small></div></div>
      <nav className="nav" aria-label="Main navigation">
        {items.map(({ to, icon: Icon, text, count }) => (
          <NavLink key={to} to={to} end={to === '/'}>
            <Icon size={16} /><span className="txt">{text}</span>{count ? <span className="count">{count}</span> : null}
          </NavLink>
        ))}
      </nav>
      <div className="side-foot">
        <span className="live"><span className={`dot ${live ? 'green' : ''}`} />{live ? 'Live stream connected' : 'Live stream offline'}</span>
        <span className="row"><ShieldAlert size={14} />{user.username} · {user.role}</span>
        <button className="btn sm ghost" onClick={logout} type="button"><LogOut size={14} />Sign out</button>
        <span className="faint" style={{ fontSize: 11 }}><a href="/legal/terms">Terms</a> · <a href="/legal/privacy">Privacy</a></span>
      </div>
    </aside>
  )
}

function SimBanner() {
  const { version } = useApp()
  const [o, setO] = useState<Overview | null>(null)
  useEffect(() => { api.get<Overview>('/overview').then(setO, () => undefined) }, [version])
  if (!o || !o.simulated_events) return null
  const all = o.simulated_events === o.events
  return (
    <div className="sim-banner" role="note">
      {all ? 'All events in this store are SIMULATED telemetry from the synthetic environment.'
        : `${o.simulated_events.toLocaleString()} of ${o.events.toLocaleString()} events are SIMULATED.`}
    </div>
  )
}
