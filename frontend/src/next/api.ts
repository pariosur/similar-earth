import { useEffect, useState, useSyncExternalStore } from 'react'
import { LANG, say } from './say'

export interface Place {
  place: string
  lat: number
  lon: number
  change: string
  warmer: number | null
  /** Probably there before the start year. */
  old?: boolean
  /** The example it is most like, when there are several. */
  like?: number | null
  name: string
  region: string
  country: string
}

export interface Search {
  id: string
  mode: 'changed' | 'looks'
  /** check: it found examples and waits for a yes. */
  status: 'running' | 'check' | 'done' | 'none' | 'failed'
  step: string
  title: string
  since: number
  note: string
  /** The known places it learned from. A change search leaves them out of places. */
  examples: (Pick<Place, 'place' | 'lat' | 'lon' | 'name' | 'region' | 'country'> & { source: string })[]
  places: Place[]
  more: boolean
  /** While it runs: how long it has been going, and about how long is left. */
  seconds?: number
  left?: number
}

export interface Saved {
  id: string
  mode: 'changed' | 'looks'
  status: Search['status']
  title: string
  places: number
  since: number
  cover: string
  /** Its place on the home page. */
  home: number | null
}

/** The agent did not search. It asks something back, says what it is about to look for, or says why it cannot. */
export interface Reply {
  status: 'ask' | 'refuse' | 'confirm' | 'choose' | 'signin'
  /** What the question is about, which may not be the side of the page it was typed on. */
  mode?: 'changed' | 'looks'
  title?: string
  /** Send this back to start the search. */
  go?: string
  message: string
  options: string[]
  /** For "looks like": the places it is fetching pictures of, before spots() says which ones to choose from. */
  trying?: string[]
  /** For a crop we have no fields of: where the map opens, so they can show one they know. */
  around?: [number, number]
  lat?: number
  lon?: number
}

/** The service speaks English. Its own sentences, wherever they are in an answer, become the language of the page. */
const OURS = ['title', 'note', 'message', 'name']
function heard<T>(x: T, key = ''): T {
  if (typeof x === 'string') return (OURS.includes(key) ? say(x) : x) as T
  if (Array.isArray(x)) return x.map((y) => (key === 'options' && typeof y === 'string' ? say(y) : heard(y))) as T
  if (x && typeof x === 'object') {
    const out = Object.fromEntries(Object.entries(x).map(([k, v]) => [k, heard(v, k)]))
    const { title, titles } = x as { title?: string; titles?: Record<string, string> }
    if (titles?.[LANG] && out.title === title) out.title = titles[LANG] // the front page has titles we wrote ourselves
    return out as T
  }
  return x
}

async function call<T>(path: string, body?: object, method = 'POST'): Promise<T> {
  const r = await fetch(path, body && {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).catch(() => null)
  if (r?.ok) return r.json().then(heard)
  const detail = r && (await r.json().catch(() => null))?.detail
  throw new Error(say(typeof detail === 'string' ? detail : 'Something went wrong. Please try again.'))
}

export const ask = (q: { question?: string; lat?: number; lon?: number; changed?: boolean; looks?: boolean; of?: string; since?: number; sure?: boolean; go?: string; spot?: number; agree?: boolean; leave_out?: string[] }) => call<Search | Reply>('/changes', { ...q, session: visit(), language: LANG })
/** A random name for this visit, gone when the tab closes, so what somebody asks one after the other stays together. */
function visit() {
  const fresh = crypto.randomUUID().replaceAll('-', '')
  try {
    const old = sessionStorage.getItem('visit') ?? fresh
    sessionStorage.setItem('visit', old)
    return old
  } catch {
    return fresh // private windows may not keep it
  }
}
export const spots = (go: string) => call<{ spots: string[] }>(`/spots/${go}`).then((x) => x.spots)
export const saved = () => call<Saved[]>('/changes')
export const more = (id: string) => call<Search>(`/changes/${id}/more`, {})
export const flag = (id: string, place: string) => call(`/changes/${id}/flag`, { place })
export const near = (lat: number, lon: number) => call<Pick<Place, 'name' | 'region' | 'country'>>(`/near?lat=${lat}&lon=${lon}`)
export const find = (q: string) => call<{ lat?: number; lon?: number }>(`/find?q=${encodeURIComponent(q)}`)
/** A map from the first version of the app, opened as a search. */
export const oldMap = (id: string) => call<Search>(`/old/${encodeURIComponent(id)}`)
export const spotPicture = (go: string, n: number) => `/spots/${go}/${n}.jpg`
export const picture = (id: string, place: string, year: number) => `/changes/${id}/${place}/${year}.jpg`

/** The visitor or the signed-in person. */
export interface Me {
  /** Google's id for this site. Empty while sign in is not set up. */
  client: string
  email: string
  name: string
  /** New searches they may still start. */
  left: number
  daily: number
  searches: Saved[]
  apps: { id: string; name: string; at: number }[]
}
export const signIn = (credential: string) => call('/me', { credential }).then(changed)
export const disconnect = (app: string) => call(`/me/apps/${encodeURIComponent(app)}`, {}, 'DELETE').then(changed)
/** An app that wants to connect: what it is called, and where the person goes back to. */
export const wants = (id: string) => call<{ app: string; to: string }>(`/allow/${encodeURIComponent(id)}`)
export const allow = (id: string, yes: boolean) => call<{ to: string }>(`/allow/${encodeURIComponent(id)}`, { yes })
export const signOut = (forget = false) => call(`/me?forget=${forget}`, {}, 'DELETE').then(changed)
const changed = () => void dispatchEvent(new Event('me'))

/** Null until it is known. Asked for again after signing in or out. */
export function useMe() {
  const [me, set] = useState<Me | null>(null)
  useEffect(() => {
    let live = true
    const get = () => void call<Me>('/me').then((x) => live && set(x), () => {})
    get()
    addEventListener('me', get)
    return () => {
      live = false
      removeEventListener('me', get)
    }
  }, [])
  return me
}

/** One search, asked for again every 2 seconds while it runs. */
export function useSearch(id: string) {
  const [d, set] = useState<Search | null>(null)
  const [error, setError] = useState('')
  const running = d?.status === 'running'
  useEffect(() => {
    let live = true
    const get = () =>
      call<Search>(`/changes/${id}`).then(
        (x) => live && (set(x), setError('')),
        (e: Error) => live && setError(e.message),
      )
    get()
    const timer = running ? setInterval(get, 2000) : undefined
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [id, running])
  return { d, error, set }
}

/** The address is the state, so every screen can be shared and the back button works. */
const watch = (f: () => void) => {
  addEventListener('popstate', f)
  return () => removeEventListener('popstate', f)
}
export const useAddress = () => new URLSearchParams(useSyncExternalStore(watch, () => location.search))
export function go(to: string) {
  const search = () => new URLSearchParams(location.search).get('s')
  const was = search()
  history.pushState({ at: Date.now() }, '', to) // tells one visit to the front page from the next
  dispatchEvent(new PopStateEvent('popstate'))
  if (!was || was !== search()) scrollTo(0, 0) // moving between places of one search keeps your spot in the tiles
}
