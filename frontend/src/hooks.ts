import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, type IncidentSummary, type LiveMessage, type User } from './api'

export interface AppCtx {
  user: User
  live: boolean
  /** Bumped on any incident/workflow/demo/reset message, so pages can refetch. */
  version: number
  subscribe: (fn: (m: LiveMessage) => void) => () => void
  logout: () => void
}
export const Ctx = createContext<AppCtx | null>(null)
export function useApp(): AppCtx {
  const c = useContext(Ctx)
  if (!c) throw new Error('useApp outside provider')
  return c
}

export const can = (u: User, role: 'analyst' | 'admin') =>
  role === 'analyst' ? u.role !== 'viewer' : u.role === 'admin'

/** GET a resource and refetch whenever `version` (or deps) change. */
export function useFetch<T>(path: string | null, deps: unknown[] = []) {
  const { version } = useApp()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [n, setN] = useState(0)
  useEffect(() => {
    if (!path) return
    let live = true
    api.get<T>(path).then((d) => { if (live) { setData(d); setError(null) } }, (e: Error) => live && setError(e.message))
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, version, n, ...deps])
  const reload = useCallback(() => setN((x) => x + 1), [])
  return { data, error, reload }
}

/** All incidents, paged through the API (the default /incidents page holds only 500). Refetches like useFetch. */
export function useAllIncidents() {
  const { version } = useApp()
  const [data, setData] = useState<IncidentSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    api.allIncidents().then((d) => { if (live) { setData(d); setError(null) } }, (e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [version])
  return { data, error }
}

/** Run an action, surface its error, and report busy state. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = useCallback(async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true); setError(null)
    try { return await fn() } catch (e) { setError((e as Error).message); return undefined } finally { setBusy(false) }
  }, [])
  return { busy, error, run }
}
