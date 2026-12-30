import { lazy, Suspense, useEffect, useRef, useState, type FormEvent, type PointerEvent, type ReactNode } from 'react'
import { useIsMobile } from '../hooks/useIsMobile'
import { allow, ask, disconnect, find, flag, go, more, oldMap, near, picture, saved, signOut, useAddress, useMe, useSearch, wants, type Place, type Reply, type Saved, type Search } from './api'
import { GoogleButton } from './GoogleButton'
import type { Dot } from './MapView'

const MapView = lazy(() => import('./MapView'))
const FIRST = 2018
const LAST = 2025
const YEARS = Array.from({ length: LAST - FIRST }, (_, i) => FIRST + 1 + i)
/** The year of the "before" picture. For "since 2021" that is 2020. */
const first = (d: { since: number }) => (d.since > FIRST ? d.since - 1 : FIRST)
const KIND = { changed: 'Changed like', looks: 'Looks like' }

const at = (s: string, more: Record<string, string> = {}) => '?' + new URLSearchParams({ s, ...more })
const point = (p: { lat: number; lon: number }) =>
  `${Math.abs(p.lat).toFixed(2)}°${p.lat < 0 ? 'S' : 'N'}, ${Math.abs(p.lon).toFixed(2)}°${p.lon < 0 ? 'W' : 'E'}`
const where = (p: Pick<Place, 'name' | 'region' | 'country'>) => [p.region, p.country].filter((x) => x && x !== p.name).join(', ')
const warmth = (p: Place) => (p.warmer == null ? '' : Math.abs(p.warmer) < 0.5 ? 'about as warm' : `${Math.abs(p.warmer).toFixed(1)} °C ${p.warmer < 0 ? 'colder' : 'warmer'}`)

const sentence = (x: string) => x[0].toUpperCase() + x.slice(1)

function Link({ to, ...rest }: { to: string; className?: string; children: ReactNode; 'aria-label'?: string; 'aria-current'?: boolean }) {
  return (
    <a
      {...rest}
      draggable={false}
      href={to || '?'}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey) return
        e.preventDefault()
        go(to || location.pathname)
      }}
    />
  )
}

const PATHS = {
  back: 'M12 4l-6 6 6 6',
  go: 'M4 10h12M11 5l5 5-5 5',
  pin: 'M10 17s5.5-5 5.5-9.3a5.5 5.5 0 0 0-11 0C4.500 12 10 17 10 17zM10 9.500a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  map: 'M3 5.500l4.500-2 5 2 4.500-2v11l-4.500 2-5-2-4.500 2zM7.500 3.500v11M12.500 5.500v11',
  grid: 'M3 3h5.500v5.500H3zM11.500 3H17v5.500h-5.500zM3 11.500h5.500V17H3zM11.500 11.500H17V17h-5.500z',
  done: 'M4 10.500l4 4 8-9',
  close: 'M5 5l10 10M15 5L5 15',
  sun: 'M10 6.500a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7zM10 1.500v2M10 16.500v2M1.500 10h2M16.500 10h2M4 4l1.400 1.400M14.600 14.600L16 16M4 16l1.400-1.400M14.600 5.400L16 4',
  moon: 'M16.500 11.800A7 7 0 0 1 8.200 3.500a7 7 0 1 0 8.300 8.300z',
}
const Icon = ({ name }: { name: keyof typeof PATHS }) => (
  <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d={PATHS[name]} />
  </svg>
)

/** Our logo, a globe of lines. Each line is a latitude, as thick as its share of land. public/favicon.svg is the same with fewer lines, for small sizes. */
const GLOBE = {
  ink: 'M19.5 3.91L19.7 3.52L20.3 3.11L21.2 2.79L22.4 2.63L24 2.68L25.8 2.92L27.7 3.29L29.8 3.7L32 4.06L34.2 4.32L36.3 4.32L38.2 4.32L40 4.32L41.6 4.32L42.8 4.32L43.7 4.32L44.3 4.23L44.5 3.91L44.5 5.55L44.3 5.23L43.7 5.14L42.8 5.14L41.6 5.14L40 5.14L38.2 5.14L36.3 5.14L34.2 5.14L32 5.39L29.8 5.75L27.7 6.16L25.8 6.53L24 6.78L22.4 6.83L21.2 6.66L20.3 6.34L19.7 5.94L19.5 5.55ZM11.4 9.57L11.7 9.18L12.7 8.71L14.2 8.24L16.2 7.86L18.8 7.68L21.7 7.75L25 8.05L28.4 8.5L32 8.98L35.6 9.41L39 9.74L42.3 9.77L45.2 9.77L47.8 9.77L49.8 9.77L51.3 9.77L52.3 9.77L52.6 9.57L52.6 10.8L52.3 10.59L51.3 10.59L49.8 10.59L47.8 10.59L45.2 10.59L42.3 10.59L39 10.63L35.6 10.95L32 11.38L28.4 11.86L25 12.31L21.7 12.61L18.8 12.68L16.2 12.5L14.2 12.13L12.7 11.65L11.7 11.18L11.4 10.8ZM6.9 15.23L7.2 15.09L8.4 14.75L10.2 14.34L12.7 13.93L15.8 13.61L19.4 13.46L23.4 13.54L27.6 13.81L32 14.2L36.4 14.62L40.6 14.99L44.6 15.23L48.2 15.23L51.3 15.23L53.8 15.23L55.6 15.23L56.8 15.23L57.1 15.23L57.1 16.05L56.8 16.05L55.6 16.05L53.8 16.05L51.3 16.05L48.2 16.05L44.6 16.05L40.6 16.29L36.4 16.65L32 17.07L27.6 17.46L23.4 17.73L19.4 17.81L15.8 17.67L12.7 17.34L10.2 16.93L8.4 16.52L7.2 16.19L6.9 16.05ZM4.1 20.68L4.5 20.68L5.7 20.59L7.8 20.28L10.6 19.92L14 19.56L18 19.28L22.4 19.16L27.1 19.24L32 19.49L36.9 19.84L41.6 20.21L46 20.53L50 20.68L53.4 20.68L56.2 20.68L58.3 20.68L59.5 20.68L59.9 20.68L59.9 21.5L59.5 21.5L58.3 21.5L56.2 21.5L53.4 21.5L50 21.5L46 21.65L41.6 21.97L36.9 22.34L32 22.69L27.1 22.94L22.4 23.02L18 22.9L14 22.62L10.6 22.26L7.8 21.9L5.7 21.59L4.5 21.5L4.1 21.5ZM4.1 42.5L4.5 42.5L5.7 42.5L7.8 42.5L10.6 42.5L14 42.5L18 42.43L22.4 42.15L27.1 41.83L32 41.53L36.9 41.32L41.6 41.25L46 41.35L50 41.59L53.4 41.9L56.2 42.22L58.3 42.48L59.5 42.5L59.9 42.5L59.9 43.32L59.5 43.32L58.3 43.34L56.2 43.6L53.4 43.92L50 44.23L46 44.46L41.6 44.57L36.9 44.5L32 44.29L27.1 43.99L22.4 43.67L18 43.39L14 43.32L10.6 43.32L7.8 43.32L5.7 43.32L4.5 43.32L4.1 43.32ZM6.9 47.95L7.2 47.95L8.4 47.95L10.2 47.95L12.7 47.95L15.8 47.95L19.4 47.95L23.4 47.95L27.6 47.72L32 47.46L36.4 47.21L40.6 47.04L44.6 46.99L48.2 47.09L51.3 47.29L53.8 47.55L55.6 47.8L56.8 47.95L57.1 47.95L57.1 48.77L56.8 48.77L55.6 48.92L53.8 49.18L51.3 49.44L48.2 49.64L44.6 49.73L40.6 49.69L36.4 49.52L32 49.27L27.6 49L23.4 48.77L19.4 48.77L15.8 48.77L12.7 48.77L10.2 48.77L8.4 48.77L7.2 48.77L6.9 48.77ZM11.4 53.41L11.7 53.41L12.7 53.41L14.2 53.41L16.2 53.41L18.8 53.41L21.7 53.41L25 53.41L28.4 53.41L32 53.31L35.6 53.11L39 52.92L42.3 52.79L45.2 52.76L47.8 52.84L49.8 53L51.3 53.2L52.3 53.4L52.6 53.41L52.6 54.23L52.3 54.24L51.3 54.44L49.8 54.64L47.8 54.8L45.2 54.87L42.3 54.84L39 54.71L35.6 54.53L32 54.32L28.4 54.23L25 54.23L21.7 54.23L18.8 54.23L16.2 54.23L14.2 54.23L12.7 54.23L11.7 54.23L11.4 54.23ZM19.5 58.37L19.7 58.72L20.3 58.86L21.2 58.86L22.4 58.86L24 58.86L25.8 58.86L27.7 58.86L29.8 58.85L32 58.54L34.2 58.14L36.3 57.69L38.2 57.28L40 57.01L41.6 56.96L42.8 57.14L43.7 57.5L44.3 57.94L44.5 58.37L44.5 60.18L44.3 60.61L43.7 61.05L42.8 61.41L41.6 61.58L40 61.53L38.2 61.26L36.3 60.85L34.2 60.4L32 60L29.8 59.7L27.7 59.68L25.8 59.68L24 59.68L22.4 59.68L21.2 59.68L20.3 59.68L19.7 59.82L19.5 60.18Z',
  edge: 'M2.5 26.14L2.9 26.14L4.3 26.14L6.5 26.1L9.4 25.83L13 25.51L17.3 25.2L21.9 24.96L26.9 24.87L32 24.94L37.1 25.17L42.1 25.47L46.7 25.79L51 26.07L54.6 26.14L57.5 26.14L59.7 26.14L61.1 26.14L61.5 26.14L61.5 26.96L61.1 26.96L59.7 26.96L57.5 26.96L54.6 26.96L51 27.02L46.7 27.3L42.1 27.62L37.1 27.92L32 28.15L26.9 28.22L21.9 28.13L17.3 27.89L13 27.58L9.4 27.26L6.5 26.99L4.3 26.96L2.9 26.96L2.5 26.96ZM2.5 37.04L2.9 37.04L4.3 37.04L6.5 37.04L9.4 37.04L13 37L17.3 36.73L21.9 36.43L26.9 36.13L32 35.92L37.1 35.84L42.1 35.93L46.7 36.16L51 36.46L54.6 36.77L57.5 37.02L59.7 37.04L61.1 37.04L61.5 37.04L61.5 37.86L61.1 37.86L59.7 37.86L57.5 37.88L54.6 38.14L51 38.45L46.7 38.75L42.1 38.97L37.1 39.06L32 38.99L26.9 38.78L21.9 38.48L17.3 38.18L13 37.91L9.4 37.86L6.5 37.86L4.3 37.86L2.9 37.86L2.5 37.86Z',
  gold: 'M2 31.59L2.5 31.59L3.8 31.59L6 31.59L9 31.55L12.7 31.29L17 30.98L21.7 30.67L26.8 30.45L32 30.37L37.2 30.45L42.3 30.67L47 30.98L51.3 31.29L55 31.55L58 31.59L60.2 31.59L61.5 31.59L62 31.59L62 32.41L61.5 32.41L60.2 32.41L58 32.41L55 32.45L51.3 32.71L47 33.02L42.3 33.33L37.2 33.55L32 33.63L26.8 33.55L21.7 33.33L17 33.02L12.7 32.71L9 32.45L6 32.41L3.8 32.41L2.5 32.41L2 32.41Z',
}
const Logo = () => (
  <Link to="" className="flex h-11 items-center gap-2 font-bold">
    <svg aria-hidden="true" width="35.2" height="35.2" viewBox="0 0 64 64" fill="currentColor" className="flex-none">
      <path d={GLOBE.ink} />
      <path d={GLOBE.edge} style={{ fill: 'color-mix(in srgb, #E3B448, currentColor)' }} />
      <path d={GLOBE.gold} fill="#E3B448" />
    </svg>
    Similar Earth
  </Link>
)

/** Light or dark. It follows the device until somebody picks one here. new.html applies the pick before the page is drawn. */
const Theme = () => {
  const [dark, setDark] = useState(() => getComputedStyle(document.documentElement).getPropertyValue('--dark').trim() === '1')
  const pick = () => {
    const next = dark ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try {
      localStorage.setItem('theme', next)
    } catch {
      // private windows may not keep it
    }
    setDark(!dark)
  }
  return (
    <button onClick={pick} aria-label={dark ? 'Use light mode' : 'Use dark mode'} className="flex size-11 flex-none items-center justify-center rounded-full hover:bg-fg/10">
      <Icon name={dark ? 'sun' : 'moon'} />
    </button>
  )
}

/** Light or dark, and everybody's own page: their searches, and signing in or out. */
const Mine = () => {
  const me = useMe()
  return (
    <span className="flex items-center">
    <Link to="?connect=1" className="flex h-11 min-w-11 flex-none items-center justify-center rounded-full px-1.5 text-[15px] font-semibold hover:bg-fg/10 md:px-3">
      MCP
    </Link>
    <Theme />
    <Link to="?mine=1" className="-mr-1.5 flex h-11 flex-none items-center rounded-full px-1.5 text-[15px] whitespace-nowrap md:mr-0 md:px-3 font-semibold hover:bg-fg/10">
      {me?.email ? 'My searches' : 'Sign in'}
    </Link>
    </span>
  )
}

const Credits = () => (
  <footer className="mt-auto px-5 py-6 text-[13px] leading-relaxed text-soft md:px-8">
    Built on AlphaEarth satellite embeddings by Google and Google DeepMind. Pictures: Copernicus Sentinel-2. Example places: ©{' '}
    <a className="underline" href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>. Place names: GeoNames. Temperatures:
    Copernicus Climate Change Service, averages for 1991 to 2020.{' '}
    <Link to="?connect=1" className="underline">MCP</Link> · <Link to="?privacy=1" className="underline">Privacy</Link>
  </footer>
)

const Warning = () => (
  <p className="text-[13px] leading-snug text-soft">
    Found with AlphaEarth, Google&apos;s satellite model, then checked in pictures by a vision model. Nobody has visited these places, so expect some mistakes.
  </p>
)

/** A picture can take a few seconds the first time somebody asks for it. If it fails it is asked for once more. */
function Picture({ src, alt, className = '' }: { src: string; alt: string; className?: string }) {
  const [state, set] = useState({ src: '', ok: true })
  const [again, setAgain] = useState('')
  const ready = state.src === src
  const failed = () => (again === src ? set({ src, ok: false }) : setTimeout(() => setAgain(src), 1500))
  return (
    <span className={`relative block aspect-square overflow-hidden bg-card ${className}`}>
      <img src={again === src ? src + '?again' : src} alt={alt} className="size-full object-cover" onLoad={() => set({ src, ok: true })} onError={failed} />
      {!ready && <span className="absolute inset-0 animate-pulse bg-card" />}
      {ready && !state.ok && <span className="absolute inset-0 flex items-center justify-center bg-card p-2 text-center text-xs text-soft">No clear picture</span>}
    </span>
  )
}

/** Sends a question and opens the search it leads to. */
function useAsk() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [reply, setReply] = useState<Reply | null>(null)
  const send = async (q: Parameters<typeof ask>[0]) => {
    setBusy(true)
    setError('')
    setReply(null)
    try {
      const r = await ask(q)
      if ('id' in r) go(at(r.id))
      else setReply(r)
    } catch (e) {
      setError((e as Error).message)
    }
    setBusy(false)
  }
  return { busy, error, reply, send }
}

function SignInFirst({ message, done }: { message: string; done: () => void }) {
  const me = useMe()
  return (
    <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
      <p className="mb-4 font-semibold">{message}</p>
      {me && <GoogleButton client={me.client} done={done} />}
      <p className="mt-4 text-[13px] text-soft">Your search starts as soon as you are signed in. Opening saved searches is always free.</p>
    </div>
  )
}

/** What the agent says back, with buttons when it asks something. */
function Answer({ error, reply, pick, start }: { error: string; reply: Reply | null; pick: (option: string) => void; start: (go: string) => void }) {
  if (!reply) return error ? <p role="alert" className="mt-4 text-[15px]">{error}</p> : null
  if (reply.status === 'confirm')
    return (
      <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
        <p className="text-[13px] font-bold tracking-wide text-accent uppercase">Is this right?</p>
        <p className="mt-1 text-lg font-bold">{reply.title}</p>
        <p className="mt-1 text-[15px] text-soft">We will look for: {reply.message}</p>
        <button className="btn btn-gold mt-4 w-full md:w-auto md:px-8" onClick={() => start(reply.go!)}>
          Yes, search. About 2 minutes
        </button>
        {reply.options.length > 0 && (
          <>
            <p className="mt-4 text-[13px] text-soft">Or search a smaller area</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {reply.options.map((o) => (
                <button key={o} className="btn h-auto min-h-11 py-2" onClick={() => pick(o)}>
                  {o}
                </button>
              ))}
            </div>
          </>
        )}
        <p className="mt-4 text-[13px] text-soft">Not what you meant? Change the words above and search again. Results are public.</p>
      </div>
    )
  if (reply.status === 'signin') return <SignInFirst message={reply.message} done={() => start(reply.go!)} />
  return (
    <div className="mt-4 rounded-[14px] bg-card p-4">
      <p className="font-semibold">{reply.message}</p>
      {reply.options.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {reply.options.map((o) => (
            <button key={o} className="btn h-auto min-h-12 py-2 text-left" onClick={() => pick(o)}>
              {o}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/** A saved search. A change has the same slider as its results. */
const STATE = { running: 'Still running', done: 'Nothing to show', none: 'Found nothing', failed: 'Something went wrong' }

const HALF: Line = { x: 50 }

function Tile({ x }: { x: Saved }) {
  const shape = 'aspect-[4/3]!'
  return (
    <Link to={at(x.id)} className="group flex flex-col">
      {!x.cover && <span className="flex aspect-[4/3] items-center justify-center rounded-xl bg-card p-3 text-center text-sm text-soft">{STATE[x.status]}</span>}
      {x.cover && (x.mode === 'changed' ? <Compare d={x} p={{ place: x.cover, name: '' }} line={HALF} shape={shape} /> : <Picture src={picture(x.id, x.cover, LAST)} alt="" className={`rounded-xl ${shape}`} />)}
      <span className="mt-2 text-sm leading-snug font-semibold group-hover:underline md:text-[15px]">{x.title}</span>
    </Link>
  )
}

const WAYS = [
  { text: 'changed like this', hint: 'Describe something new. See each place before and after, from 2018 to 2025.', try: 'New solar farms in Chile' },
  { text: 'looks like this', hint: 'Name a place or a landscape. See where else on Earth looks the same.', try: 'Places like Tuscany, but warmer' },
]

function Ask({ start, looks }: { start: string; looks: boolean }) {
  const [text, setText] = useState(start)
  const [list, setList] = useState<Saved[]>([])
  const [all, setAll] = useState(false)
  const { busy, error, reply, send } = useAsk()
  useEffect(() => {
    document.title = 'Similar Earth'
    saved().then(setList, () => {})
  }, [])
  const mine = list.filter((x) => (x.mode === 'looks') === looks)
  const home = mine.filter((x) => x.home != null).sort((a, b) => a.home! - b.home!)
  const other = mine.filter((x) => x.home == null)
  const way = WAYS[looks ? 1 : 0]
  const pick = (to: boolean) => {
    // in the address, so the back button returns to the same side. Not a new step in the history
    const a = new URLSearchParams(location.search)
    if (to) a.set('looks', '1')
    else a.delete('looks')
    history.replaceState(null, '', a.size ? `?${a}` : location.pathname)
    dispatchEvent(new PopStateEvent('popstate'))
    setAll(false)
  }
  const group = (title: string, items: Saved[]) =>
    items.length > 0 && (
      <section>
        <h2 className="mt-7 mb-3 text-lg font-bold md:mt-9 md:mb-4 md:text-xl">{title}</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">{items.map((x) => <Tile key={x.id} x={x} />)}</div>
      </section>
    )
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length < 3) return
    history.replaceState(null, '', '?' + new URLSearchParams({ q: text, ...(looks && { looks: '1' }) })) // a reload keeps the words
    send({ question: text, looks })
  }
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex items-center justify-between px-5 pt-4 md:px-8">
        <Logo />
        <Mine />
      </header>
      <main className="mx-auto w-full max-w-[1120px] px-5 pt-9 pb-10 md:px-6 md:pt-8">
        <div className="mx-auto max-w-[772px] md:text-center">
          <h1 className="text-[30px] leading-[1.2] font-bold tracking-tight text-balance md:text-[46px] md:leading-[1.12]">Find anywhere on Earth that</h1>
          <div className="mt-4 grid grid-cols-2 gap-1.5 rounded-[18px] bg-card p-1.5 md:mx-auto md:mt-5 md:max-w-[640px]" role="group" aria-label="What to find">
            {WAYS.map((w, i) => (
              <button key={w.text} aria-pressed={looks === !!i} onClick={() => pick(!!i)} className={`h-14 rounded-[13px] px-1 text-[17px] font-bold tracking-tight md:h-[68px] md:text-[28px] ${looks === !!i ? 'bg-gold text-night' : 'hover:bg-fg/10'}`}>
                {w.text}
              </button>
            ))}
          </div>
          <p className="mt-4 mb-4 text-[15px] text-soft md:mb-6 md:text-[17px]" aria-live="polite">{way.hint}</p>
        <form onSubmit={submit} className="flex h-14 items-center gap-2 rounded-full border border-line bg-card pr-1.5 pl-5 focus-within:border-gold md:h-16">
          <input
            aria-label={way.hint}
            placeholder={way.try}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            className="h-11 min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-fg/65 md:text-[17px]"
          />
          <button aria-label="Search" disabled={busy} className="flex size-11 flex-none items-center justify-center rounded-full bg-gold text-night disabled:animate-pulse md:size-[52px]">
            <Icon name="go" />
          </button>
        </form>
        <div aria-live="polite" className="text-left">
          {busy && (
            <p className="mt-4 flex items-center gap-2.5 text-[15px] text-soft">
              <span className="size-3 flex-none animate-pulse rounded-full bg-gold" />
              Working out what you mean. This usually takes 5 to 10 seconds.
            </p>
          )}
          <Answer error={error} reply={reply} pick={(o) => send({ question: `${text} (${o})`, looks, sure: true })} start={(id) => send({ go: id })} />
        </div>
          <Link to={looks ? '?pick=1&looks=1' : '?pick=1'} className="btn mt-3 hover:bg-fg/10 md:mx-auto md:mt-4 md:w-fit md:px-6">
            <Icon name="pin" />
            Or pick a place on the map
          </Link>
        </div>
        {group('Try one of these', home)}
        {all && group('More searches', other)}
        {!all && other.length > 0 && (
          <button className="btn mt-6 md:mx-auto md:w-fit md:px-8" onClick={() => setAll(true)}>
            Show {other.length} more
          </button>
        )}
      </main>
      <Credits />
    </div>
  )
}

const Page = ({ title, back, children }: { title: string; back: string; children: ReactNode }) => (
  <div className="flex min-h-dvh flex-col">
    <header className="flex items-center gap-1 px-5 py-4 md:gap-8 md:border-b md:border-fg/10 md:px-8">
      <span className="hidden md:block">
        <Logo />
      </span>
      <Link to={back} aria-label="Back" className="-ml-3 flex size-11 flex-none items-center justify-center md:hidden">
        <Icon name="back" />
      </Link>
      <Link to={'?' + new URLSearchParams({ q: title })} aria-label={`Change the search: ${title}`} className="h-11 max-w-[620px] min-w-0 flex-1 truncate rounded-full border border-fg/15 bg-card px-4 text-sm leading-[42px]">
        {title}
      </Link>
      <span className="hidden md:ml-auto md:block">
        <Mine />
      </span>
    </header>
    {children}
    <Credits />
  </div>
)

function Working({ d }: { d: Search }) {
  const found = d.examples.length > 0
  const checking = found && d.step.startsWith('Checked')
  const { seconds = 0, left = 0 } = d
  const row = (state: 'done' | 'now' | 'next', text: string) => (
    <li className={`flex items-center gap-2.5 ${state === 'next' ? 'text-fg/60' : ''}`} aria-current={state === 'now' ? 'step' : undefined}>
      {state === 'done' ? <span className="text-accent"><Icon name="done" /></span> : <span className={`m-1 size-3 flex-none rounded-full ${state === 'now' ? 'animate-pulse bg-gold' : 'border border-fg/40'}`} />}
      {text}
    </li>
  )
  return (
    <section className="flex flex-col gap-4 rounded-[14px] bg-card p-4 md:p-5">
      <div>
        <div className="flex justify-between gap-3 text-[15px]">
          <p className="font-bold">Your search is running</p>
          <p className="text-soft">{seconds > 200 ? 'Taking longer than usual' : left > 90 ? 'About 2 minutes left' : left > 45 ? 'About 1 minute left' : 'Less than a minute left'}</p>
        </div>
        <div role="progressbar" aria-label="Search progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((100 * seconds) / (seconds + left || 1))} className="mt-2.5 h-2 overflow-hidden rounded-full bg-fg/10">
          <div className="h-full rounded-full bg-gold transition-[width] duration-[2s] ease-linear" style={{ width: `${Math.max(3, (100 * seconds) / (seconds + left || 1))}%` }} />
        </div>
      </div>
      <ol aria-live="polite" className="flex flex-col gap-2 text-[15px] font-semibold">
        {row(found ? 'done' : 'now', found ? `Found ${d.examples.length} real examples to learn from` : d.step === 'Starting' ? 'Looking for real examples' : d.step)}
        {row(checking ? 'done' : found ? 'now' : 'next', 'Search the satellite data for places that changed the same way')}
        {row(checking ? 'now' : 'next', checking ? `${d.step}, ${d.places.length} look right so far` : 'Check each place in before and after pictures')}
      </ol>
      {found && (
        <ul className="flex gap-2 overflow-x-auto" aria-label="The examples">
          {d.examples.slice(0, 12).map((e, i) => (
            <li key={i} className="w-14 flex-none">
              <Picture src={picture(d.id, `e${i}`, LAST)} alt={e.name || point(e)} className="rounded-lg" />
            </li>
          ))}
        </ul>
      )}
      <p className="text-[13px] text-soft">You can reload or close this page. The search keeps running, and this link will show the results.</p>
    </section>
  )
}

const HIDDEN = 'not-a-match'
const hidden = (): string[] => JSON.parse(localStorage.getItem(HIDDEN) ?? '[]')

/** Where the line starts, in percent. A new object puts every line back, even when the number is the same. */
type Line = { x: number }

function YearSwitch({ line, set, from, year = LAST }: { line: Line; set: (l: Line) => void; from: number; year?: number }) {
  return (
    <div className="flex w-full gap-1 rounded-[14px] bg-card p-1 md:w-72" role="group" aria-label="Which year to show">
      {([[100, String(from)], [50, 'Both'], [0, String(year)]] as const).map(([x, text]) => (
        <button key={x} aria-pressed={x === line.x} onClick={() => set({ x })} className={`h-11 flex-1 rounded-[10px] text-sm font-bold ${x === line.x ? 'bg-gold text-night' : 'hover:bg-fg/10'}`}>
          {text}
        </button>
      ))}
    </div>
  )
}

/** 2018 left of the line, a later year right of it. When it stays open it is shorter, so the buttons under it are on the screen. The line follows the mouse, or a finger moving sideways. */
function Compare({ d, p, line, year = LAST, stay = false, shape = stay ? 'md:aspect-[4/3]!' : '' }: { d: Search | Saved; p: Pick<Place, 'place' | 'name'>; line: Line; year?: number; stay?: boolean; shape?: string }) {
  const [moved, setMoved] = useState<{ x: number; line: Line } | null>(null)
  const down = useRef<number | null>(null)
  const dragged = useRef(false)
  const x = moved?.line === line ? moved.x : line.x
  const move = (e: PointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse' && down.current === null) return
    if (down.current !== null && Math.abs(e.clientX - down.current) > 6) dragged.current = true
    const box = e.currentTarget.getBoundingClientRect()
    setMoved({ line, x: Math.min(100, Math.max(0, ((e.clientX - box.left) / box.width) * 100)) })
  }
  return (
    <span
      className="relative block touch-pan-y overflow-hidden rounded-xl select-none"
      onPointerDown={(e) => {
        down.current = e.clientX
        dragged.current = false
      }}
      onPointerMove={move}
      onPointerUp={() => (down.current = null)}
      onPointerCancel={() => (down.current = null)}
      onPointerLeave={(e) => {
        down.current = null
        if (e.pointerType === 'mouse' && !stay) setMoved(null)
      }}
      onClickCapture={(e) => {
        if (!dragged.current) return
        e.preventDefault() // sliding is not opening
        e.stopPropagation()
      }}
    >
      <Picture src={picture(d.id, p.place, year)} alt={p.name && `${p.name} in ${year}`} className={shape} />
      <span className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - x}% 0 0)` }}>
        <Picture src={picture(d.id, p.place, first(d))} alt={p.name && `The same place in ${first(d)}`} className={shape} />
      </span>
      {x > 0 && x < 100 && <span className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_4px_#000]" style={{ left: `${x}%` }} />}
      {x > 25 && <span className="year bottom-2 left-2">{first(d)}</span>}
      {x < 75 && <span className="year right-2 bottom-2">{year}</span>}
    </span>
  )
}

function Card({ d, p, n, line, to, open }: { d: Search; p: Place; n: number; line: Line; to: string; open: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (open) box.current?.scrollIntoView({ block: 'nearest' }) // the arrow keys can reach a tile that is off the screen
  }, [open])
  return (
    <div ref={box} className="scroll-my-5">
    <Link to={to} aria-current={open} className={`flex flex-col rounded-xl ${open ? 'outline-3 outline-offset-4 outline-gold' : ''}`}>
      <span className="relative">
        {d.mode === 'changed' ? <Compare d={d} p={p} line={line} /> : <Picture src={picture(d.id, p.place, LAST)} alt={p.name} className="rounded-xl" />}
        <span className="number pointer-events-none absolute top-2 left-2">{n}</span>
      </span>
      <span className="mt-1.5 text-sm leading-snug font-semibold">{p.name}</span>
      <span className="text-xs leading-snug text-soft">{[where(p), warmth(p)].filter(Boolean).join(' · ')}</span>
      {d.mode === 'looks' && p.change && <span className="mt-1 text-[13px] leading-snug">{sentence(p.change)}</span>}
    </Link>
    </div>
  )
}

const GRID = 'grid grid-cols-2 gap-3 md:grid-cols-[repeat(auto-fill,minmax(220px,1fr))] md:gap-x-4 md:gap-y-5'

/** Any start year. 2019 is left out because the first pictures are from the summer of 2018, so it would show the same places. */
function Since({ d }: { d: Search }) {
  const { busy, error, reply, send } = useAsk()
  return (
    <div>
      <label className="flex h-11 items-center gap-2 text-[13px] font-semibold">
        New since
        <select value={d.since} disabled={busy || d.status === 'running'} onChange={(e) => send({ of: d.id, since: Number(e.target.value) })} className="h-11 rounded-[10px] border border-line bg-card px-3 text-base disabled:opacity-60 md:text-sm">
          {[FIRST, ...YEARS.slice(1)].map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
      </label>
      <Answer error={error} reply={reply} pick={() => {}} start={(id) => send({ go: id })} />
    </div>
  )
}

function Results({ d, set, map, p: open }: { d: Search; set: (d: Search) => void; map: boolean; p?: Place }) {
  const phone = useIsMobile()
  const [country, setCountry] = useState('')
  const [line, setLine] = useState<Line>({ x: 50 })
  const [error, setError] = useState('')
  const [all, setAll] = useState(false)
  const places = d.places.map((p, i) => ({ p, n: i + 1 })).filter(({ p }) => !hidden().includes(p.place))
  const countries = [...new Set(places.map(({ p }) => p.country))]
  const here = places.filter(({ p }) => !country || p.country === country)
  const older = here.filter(({ p }) => p.old)
  const shown = here.filter(({ p }) => !p.old || all || open?.old)
  const example = d.examples[0]
  const looks = d.mode === 'looks'
  const to = (p?: Place) => at(d.id, { ...(map && { map: '1' }), ...(p && { p: p.place }) })
  const dots: Dot[] = shown.map(({ p, n }) => ({ lat: p.lat, lon: p.lon, number: n, label: `${n}. ${p.name}`, href: to(p) }))
  if (looks) dots.push(...d.examples.map((e) => ({ ...e, label: `Example: ${e.name}` })))
  const showMap = shown.length > 0 && (!phone || map)
  const yours = looks && example && (
    <div className="relative">
      <Picture src={picture(d.id, 'e0', LAST)} alt={`Your example, ${example.name}`} className="aspect-[5/2]! rounded-[14px] md:aspect-[16/9]!" />
      <span className="absolute top-3 left-3 rounded-md bg-night/85 text-white px-2.5 py-1 text-[13px] font-bold">{d.examples.length > 1 ? `One of ${d.examples.length} examples` : 'Your example'}: {example.name}</span>
    </div>
  )
  const detail = open && <Detail d={d} p={open} list={shown.map(({ p }) => p)} to={to} />
  const card = ({ p, n }: (typeof shown)[number]) => <Card key={p.place} d={d} p={p} n={n} line={line} to={to(p)} open={p === open} />
  const showMore = () => more(d.id).then(set, (e: Error) => setError(e.message))
  return (
    <Page title={d.title} back="">
      <main className="flex flex-col gap-3 px-5 md:gap-5 md:px-8 md:pt-5">
        <h1 className="sr-only">{d.title}</h1>
        <div className="flex flex-col gap-3 md:flex-row md:flex-wrap md:items-center md:gap-6">
          <div className="flex items-center gap-3 rounded-[14px] bg-card p-2.5 md:min-w-[340px]">
            {example && !looks && <Picture src={picture(d.id, 'e0', LAST)} alt="" className="w-12 flex-none rounded-[10px]" />}
            <div className="min-w-0 flex-1">
              <div className="tag">{KIND[d.mode]}</div>
              <div className="text-sm leading-snug font-semibold">{looks || d.since > FIRST ? d.title : `${d.title}, ${FIRST} to ${LAST}`}</div>
            </div>
            <Link to={'?' + new URLSearchParams({ q: d.title, ...(looks && { looks: '1' }) })} className="flex h-11 items-center px-1 text-[13px] font-semibold underline">
              Change
            </Link>
          </div>
          {!looks && <Since d={d} />}
          {countries.length > 1 && (
            <div className="flex gap-2 overflow-x-auto md:flex-wrap" role="group" aria-label="Show one country">
              {['', ...countries].map((c) => (
                <button key={c} aria-pressed={c === country} onClick={() => setCountry(c)} className={`h-11 flex-none rounded-full border px-3.5 text-[13px] ${c === country ? 'border-gold bg-gold font-bold text-night' : 'border-line font-semibold'}`}>
                  {c || 'All'}
                </button>
              ))}
            </div>
          )}
        </div>
        {d.status === 'running' && !looks && <Working d={d} />}
        {d.status === 'running' && looks && (
          <p aria-live="polite" className="flex items-center gap-2.5 text-[15px] font-semibold">
            <span className="m-1 size-3 flex-none animate-pulse rounded-full bg-gold" />
            Comparing pictures with your example. This takes up to a minute.
          </p>
        )}
        {(d.status === 'none' || d.status === 'failed' || (d.status === 'done' && !shown.length)) && (
          <section className="rounded-[14px] bg-card p-4">
            <h2 className="font-semibold">{d.status === 'failed' ? 'This search did not finish' : 'We found no places to show'}</h2>
            <p className="mt-1 mb-4 text-[15px] text-soft">{d.note || 'Try a bigger area, or describe the change in other words.'}</p>
            <Link to={'?' + new URLSearchParams({ q: d.title, ...(looks && { looks: '1' }) })} className="btn btn-gold md:w-60">
              {d.status === 'failed' ? 'Try again' : 'Change the search'}
            </Link>
          </section>
        )}
        {here.length > 0 && (
          <>
            <Warning />
            {d.note && <p className="text-[13px] text-soft">{d.note}</p>}
            {d.since > FIRST && (
              <p className="text-[13px] text-soft">Approximately since {d.since}. Dates come from yearly pictures, with above 70% accuracy in our tests.</p>
            )}
            {phone && !map && yours && <div className="sticky top-0 z-10 -mx-5 bg-ink px-5 py-2">{yours}</div>}
            <div className="flex flex-wrap items-start gap-6">
              {!(phone && map) && (
                <div className="flex min-w-0 flex-[3_1_480px] flex-col gap-5">
                  {d.mode === 'changed' && (
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                      <YearSwitch line={line} set={setLine} from={first(d)} />
                      <p className="text-[13px] text-soft">Slide across a picture to compare.</p>
                    </div>
                  )}
                  <div className={GRID}>
                    {shown.filter(({ p }) => !p.old).map(card)}
                  </div>
                  {d.more && <button className="btn" onClick={showMore}>Show more</button>}
                  {older.length > 0 && d.status !== 'running' && (
                    <>
                      <button className="flex h-11 w-fit items-center text-sm font-semibold underline" aria-expanded={shown.some(({ p }) => p.old)} onClick={() => (open?.old && go(to()), setAll(!shown.some(({ p }) => p.old)))}>
                        {shown.some(({ p }) => p.old) ? 'Hide' : 'Show'} {older.length} that look{older.length === 1 && 's'} older
                      </button>
                      <div className={GRID}>{shown.filter(({ p }) => p.old).map(card)}</div>
                    </>
                  )}
                  {error && <p role="alert" className="text-sm">{error}</p>}
                </div>
              )}
              {showMap && (
                <div className={`-mx-5 flex flex-[2_1_480px] flex-col gap-4 md:sticky md:top-5 md:mx-0 ${open ? 'md:h-[calc(100dvh-40px)]' : 'md:h-[min(calc(100dvh-40px),720px)]'} md:min-w-0`}>
                  {!phone && detail ? (
                    <div className="-m-1 overflow-y-auto p-1">{detail}</div>
                  ) : (
                    <>
                      {!phone && yours}
                      <div className="h-[55vh] min-h-0 overflow-hidden md:h-auto md:flex-1 md:rounded-2xl">
                        <Suspense>
                          <MapView dots={dots} />
                        </Suspense>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
            {phone && (
              <Link to={at(d.id, map ? {} : { map: '1' })} className="btn">
                <Icon name={map ? 'grid' : 'map'} />
                {map ? 'Back to pictures' : 'Show all on the map'}
              </Link>
            )}
          </>
        )}
      </main>
      {phone && detail && <div className="fixed inset-0 z-20 overflow-y-auto overscroll-contain bg-ink px-5 py-3">{detail}</div>}
    </Page>
  )
}

function MoreLikeThis({ p, changed }: { p: Place; changed: boolean }) {
  const { busy, error, reply, send } = useAsk()
  return (
    <>
      <button className="btn btn-gold flex-[1.4]" disabled={busy} onClick={() => send({ lat: p.lat, lon: p.lon, changed })}>
        {busy ? 'Looking...' : 'More like this'}
      </button>
      <div aria-live="polite" className="order-last w-full empty:hidden">
        <Answer error={error} reply={reply} pick={(question) => send({ question, lat: reply?.lat, lon: reply?.lon, sure: true })} start={(id) => send({ go: id })} />
      </div>
    </>
  )
}

/** One place up close. Beside the tiles on a desktop, over them on a phone, so nobody has to go back to see the next one. */
function Detail({ d, p, list, to }: { d: Search; p: Place; list: Place[]; to: (p?: Place) => string }) {
  const phone = useIsMobile()
  const [year, setYear] = useState(LAST)
  const [line, setLine] = useState<Line>({ x: 50 })
  const i = list.findIndex((x) => x.place === p.place)
  const before = to(list[i - 1])
  const after = to(list[i + 1])
  const looks = d.mode === 'looks'
  const example = d.examples[p.like ?? 0]
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).closest('input, .maplibregl-map')) return
      if (e.key === 'ArrowLeft' && i > 0) go(before)
      if (e.key === 'ArrowRight' && i >= 0 && i < list.length - 1) go(after)
      if (e.key === 'Escape') go(to())
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })
  const reject = () => {
    localStorage.setItem(HIDDEN, JSON.stringify([...hidden(), p.place]))
    flag(d.id, p.place).catch(() => {})
    go(after)
  }
  const step = (on: boolean, href: string, label: string, icon: ReactNode) =>
    on ? (
      <Link to={href} aria-label={label} className="flex size-11 items-center justify-center rounded-full bg-card hover:bg-fg/10">{icon}</Link>
    ) : (
      <span className="flex size-11 items-center justify-center opacity-25">{icon}</span>
    )
  const big = (place: string, label: string) => (
    <div className="relative">
      <Picture src={picture(d.id, place, LAST)} alt={label} className="rounded-[14px]" />
      <span className="absolute top-2 left-2 rounded-md bg-night/85 text-white px-2 py-0.5 text-xs font-bold">{label}</span>
    </div>
  )
  return (
    <section aria-label={p.name} className="flex flex-col gap-3">
      <div className="sticky top-0 z-10 flex items-center gap-2 bg-ink py-1">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-xl leading-tight font-bold">{p.name}</h2>
          <div className="truncate text-[13px] text-soft">{[i >= 0 && `${i + 1} of ${list.length}`, where(p), warmth(p)].filter(Boolean).join(' · ')}</div>
        </div>
        {step(i > 0, before, 'Previous place', <Icon name="back" />)}
        {step(i >= 0 && i < list.length - 1, after, 'Next place', <span className="rotate-180"><Icon name="back" /></span>)}
        {step(true, to(), 'Close', <Icon name="close" />)}
      </div>
      {looks ? (
        <div className="grid gap-3 md:grid-cols-2">
          {big(`e${p.like ?? 0}`, d.examples.length > 1 ? `Example: ${example.name}` : 'Your example')}
          {big(p.place, 'Match')}
        </div>
      ) : (
        <>
          <Compare d={d} p={p} line={line} year={year} stay />
          <YearSwitch line={line} set={setLine} from={first(d)} year={year} />
          <div className="rounded-[14px] bg-card p-3">
            <h3 className="text-[13px] font-semibold">Compare {first(d)} with</h3>
            <div className="mt-2 flex gap-1" role="group" aria-label={`Year to compare with ${first(d)}`}>
              {YEARS.filter((y) => y > first(d)).map((y) => (
                <button key={y} aria-pressed={y === year} aria-label={String(y)} onClick={() => setYear(y)} className={`h-11 flex-1 rounded-[10px] text-xs font-bold ${y === year ? 'bg-gold text-night' : 'hover:bg-fg/10'}`}>
                  {`'${y % 100}`}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
      {p.change && (
        <div className="rounded-[14px] bg-card p-3 text-sm leading-snug">
          <div className="tag mb-1">{looks ? 'Why it matches' : `What the pictures show in ${LAST}`}</div>
          {sentence(p.change)}
        </div>
      )}
      {!looks && example && (
        <div className="flex items-center gap-3 rounded-[14px] bg-card p-3">
          {[FIRST, LAST].map((y) => <Picture key={y} src={picture(d.id, 'e0', y)} alt={`The example in ${y}`} className="w-14 flex-none rounded-lg" />)}
          <div className="min-w-0">
            <div className="tag">An example it learned from</div>
            <div className="text-sm leading-snug font-semibold">{example.name || point(example)}</div>
          </div>
        </div>
      )}
      <p className="text-[13px] text-soft">
        {point(p)}.{!looks && ' The yellow box is 320 m wide. That is the square that matched.'}
      </p>
      {phone && <Warning />}
      <div className="flex flex-wrap gap-2.5">
        <MoreLikeThis key={p.place} p={p} changed={!looks} />
        <button className="btn flex-1" onClick={reject}>Not a match</button>
      </div>
    </section>
  )
}

function Found({ id, place, map }: { id: string; place: string | null; map: boolean }) {
  const { d, error, set } = useSearch(id)
  const title = d?.title
  useEffect(() => {
    if (title) document.title = `${title} | Similar Earth`
  }, [title])
  if (!d)
    return (
      <Page title="Search" back="">
        <p className="px-5 text-soft md:px-8 md:pt-5">{error || 'Opening...'}</p>
      </Page>
    )
  return <Results d={d} set={set} map={map} p={d.places.find((x) => x.place === place)} />
}

function PickPlace({ looks }: { looks: boolean }) {
  const [spot, setSpot] = useState<{ lat: number; lon: number } | null>(null)
  const [name, setName] = useState('')
  const [center, setCenter] = useState<{ lat: number; lon: number }>()
  const [none, setNone] = useState(false)
  const { busy, error, reply, send } = useAsk()
  useEffect(() => {
    if (!spot) return
    let live = true
    near(spot.lat, spot.lon).then((n) => live && setName([n.name, where(n)].filter(Boolean).join(', ')), () => {})
    return () => {
      live = false
    }
  }, [spot])
  const search = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const r = await find(String(new FormData(e.currentTarget).get('town'))).catch(() => ({}) as { lat?: number; lon?: number })
    setNone(r.lat == null)
    if (r.lat != null && r.lon != null) setCenter({ lat: r.lat, lon: r.lon })
  }
  return (
    <main className="flex h-dvh flex-col md:block">
      <h1 className="sr-only">Pick a place on the map</h1>
      <div className="relative min-h-0 flex-1 md:h-full">
        <Suspense>
          <MapView center={center} onCenter={(lat, lon) => setSpot({ lat, lon })} />
        </Suspense>
        <svg aria-hidden="true" width="44" height="56" viewBox="0 0 44 56" className="pointer-events-none absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-full">
          <path d="M22 54S40 36 40 21a18 18 0 0 0-36 0c0 15 18 33 18 33z" fill="#E3B448" stroke="#12121a" strokeWidth="3" />
          <circle cx="22" cy="21" r="6.500" fill="#12121a" />
        </svg>
        <form onSubmit={search} className="absolute top-4 right-16 left-5 flex gap-2 md:left-8 md:w-[420px]">
          <Link to={looks ? '?looks=1' : ''} aria-label="Back" className="flex size-11 flex-none items-center justify-center rounded-full bg-ink/90">
            <Icon name="back" />
          </Link>
          <input name="town" aria-label="Search for a town" placeholder="Search for a town" onChange={() => setNone(false)} className="h-11 min-w-0 flex-1 rounded-full border border-line bg-ink/90 px-4 text-base placeholder:text-fg/65" />
        </form>
      </div>
      <div className="flex flex-col gap-3 bg-ink p-5 md:absolute md:top-20 md:left-8 md:w-[360px] md:rounded-[18px]">
        <div aria-live="polite">
          <div className="tag">Under the pin</div>
          <div className="font-bold">{none ? 'No town by that name' : (spot && name) || 'Move the map to start'}</div>
          {spot && <div className="text-xs text-soft">{point(spot)}</div>}
        </div>
        <p className="text-[13px] text-soft">Move the map until the pin sits on your example, and zoom in close. Changes are from 2018 to 2025.</p>
        <div className={`flex gap-3 ${looks ? 'flex-col-reverse' : 'flex-col'}`}>
          <button className={looks ? 'btn' : 'btn btn-gold'} disabled={!spot || busy} onClick={() => spot && send({ ...spot, changed: true })}>
            Find places that changed like this
          </button>
          <button className={looks ? 'btn btn-gold' : 'btn'} disabled={!spot || busy} onClick={() => spot && send(spot)}>
            Find places that look like this
          </button>
        </div>
        <div aria-live="polite">
          {busy && <p className="text-sm text-soft">Looking at this spot...</p>}
          <Answer error={error} reply={reply} pick={(question) => send({ question, lat: reply?.lat, lon: reply?.lon, sure: true })} start={(id) => send({ go: id })} />
        </div>
      </div>
    </main>
  )
}

/** A link from the first version of the app. */
function OldMap({ id }: { id: string }) {
  const [error, setError] = useState('')
  useEffect(() => {
    // replaces the address, so the back button does not land here again
    oldMap(id).then((d) => (history.replaceState(null, '', at(d.id)), dispatchEvent(new PopStateEvent('popstate'))), (e: Error) => setError(e.message))
  }, [id])
  return (
    <Page title="Shared map" back="">
      <p className="px-5 text-soft md:px-8 md:pt-5">{error || 'Opening this map...'}</p>
    </Page>
  )
}

function Simple({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} | Similar Earth`
  }, [title])
  return (
  <div className="flex min-h-dvh flex-col">
    <header className="flex items-center justify-between px-5 pt-4 md:px-8">
      <Logo />
      <Theme />
    </header>
    <main className="mx-auto w-full max-w-[1120px] px-5 pt-8 pb-10 md:px-6">
      <h1 className="text-[28px] font-bold tracking-tight md:text-[36px]">{title}</h1>
      {children}
    </main>
    <Credits />
  </div>
  )
}

function MySearches() {
  const me = useMe()
  const [sure, setSure] = useState(false)
  const [error, setError] = useState('')
  const leave = (forget: boolean) => signOut(forget).then(() => go(''), (e: Error) => setError(e.message))
  if (!me) return <Simple title="My searches"><p className="mt-4 text-soft">Loading...</p></Simple>
  return (
    <Simple title={me.email ? 'My searches' : 'Sign in'}>
      {me.email ? (
        <p className="mt-2 text-[15px] text-soft">
          Signed in as {me.name || me.email}. {me.left} of {me.daily} new searches left today.
        </p>
      ) : (
        <section className="mt-4 max-w-[560px] rounded-[14px] bg-card p-4 md:p-5">
          <p className="mb-4 text-[15px]">Get {me.daily} new searches a day, and find your searches again on any device.</p>
          <GoogleButton client={me.client} done={() => {}} />
        </section>
      )}
      {me.searches.length > 0 ? (
        <>
          {!me.email && <h2 className="mt-8 text-lg font-bold">Your searches in this browser</h2>}
          <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">{me.searches.map((x) => <Tile key={x.id} x={x} />)}</div>
        </>
      ) : (
        me.email && <p className="mt-6 text-[15px]">Nothing here yet. Searches you start or ask for will show up here.</p>
      )}
      {me.apps.length > 0 && (
        <section className="mt-12 max-w-[560px]">
          <h2 className="text-lg font-bold">Connected apps</h2>
          <ul className="mt-2 border-t border-line">
            {me.apps.map((x) => (
              <li key={x.id} className="flex items-center justify-between gap-3 border-b border-line py-2 text-[15px]">
                <span className="min-w-0 break-words">{x.name} <span className="text-soft">since {new Date(x.at * 1000).toLocaleDateString('en', { day: 'numeric', month: 'long', year: 'numeric' })}</span></span>
                <button className="btn h-11 flex-none" onClick={() => disconnect(x.id).catch((e: Error) => setError(e.message))}>Disconnect</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {me.email && (
        <section className="mt-12 flex flex-wrap items-center gap-3 border-t border-fg/10 pt-6">
          <button className="btn px-6" onClick={() => leave(false)}>Sign out</button>
          {sure ? (
            <>
              <p className="text-[15px]">Delete your account, this list and what you asked through connected apps? The searches themselves stay public, without your name.</p>
              <button className="btn px-6" onClick={() => leave(true)}>Yes, delete my account</button>
              <button className="btn px-6" onClick={() => setSure(false)}>Keep it</button>
            </>
          ) : (
            <button className="h-11 px-3 text-sm text-soft underline" onClick={() => setSure(true)}>Delete my account</button>
          )}
          {error && <p role="alert" className="w-full text-[15px]">{error}</p>}
        </section>
      )}
    </Simple>
  )
}

/** An app, such as Claude, wants to use the connector as this person. The other side is change/apps.py. */
function Allow({ id }: { id: string }) {
  const me = useMe()
  const [app, setApp] = useState<{ app: string; to: string }>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    wants(id).then(setApp, (e: Error) => setError(e.message))
  }, [id])
  const answer = (yes: boolean) => {
    setBusy(true)
    allow(id, yes).then(({ to }) => location.assign(to), (e: Error) => {
      setError(e.message)
      setBusy(false)
    })
  }
  if (error) return <Simple title="Connect an app"><p role="alert" className="mt-4 text-[15px]">{error}</p></Simple>
  if (!app || !me) return <Simple title="Connect an app"><p className="mt-4 text-soft">Loading...</p></Simple>
  return (
    <Simple title={`Connect ${app.app}`}>
      <section className="mt-4 flex max-w-[560px] flex-col gap-4 rounded-[14px] bg-card p-4 text-[15px] leading-relaxed md:p-5">
        <p><b>{app.app}</b> will be able to open the saved searches and their pictures for you.</p>
        <p><b>We keep what you ask through it</b> and the searches it opens, with your account. It shows us what people look for. You can disconnect it, or delete your account and all of this, in My searches.</p>
        {me.email ? (
          <>
            <p className="text-soft">Signed in as {me.email}. Next you go back to <b className="break-all text-fg">{app.to}</b>. If you did not start this, press Cancel.</p>
            <div className="flex flex-wrap gap-3">
              <button className="btn btn-gold px-8" disabled={busy} onClick={() => answer(true)}>Allow</button>
              <button className="btn px-6" disabled={busy} onClick={() => answer(false)}>Cancel</button>
            </div>
          </>
        ) : (
          <>
            <p className="text-soft">Sign in first.</p>
            <GoogleButton client={me.client} done={() => {}} />
          </>
        )}
      </section>
    </Simple>
  )
}

const RULES = [
  ['What everybody can see', 'Every search has a public page with a title written by AI, the places found and the pictures. It never says who asked, and it does not show your exact words.'],
  ['What we send to others', 'Your question goes to Google Gemini, which works out what to look for. The search runs on Google Cloud. If you open a map, your browser loads it from Esri, and the lettering of this site comes from Google Fonts.'],
  ['If you sign in', 'We keep the account number Google gives us, your name, your email and the list of your searches. We do not get your password. We do not send you email, and we do not sell or share any of this.'],
  ['If you connect an app', 'When you use our connector in Claude or another app, we keep what you ask through it, the searches it opens and the name of the app, with your account. We use this to see what people look for and to make the searches better. We do not see the rest of your chat. You can disconnect the app in My searches.'],
  ['Cookies', 'One cookie, set when you start your first new search or sign in. It keeps you signed in for up to 90 days and counts your searches. No ads.'],
  ['Counting visits', 'We count visits with Cloudflare Web Analytics. It uses no cookies and does not store your network address. Our servers also keep a log of the pages opened and the network address, for up to 30 days, to fix problems.'],
  ['Limits', 'Your network address is used for one day to limit how many new searches come from the same place without an account. If you report a wrong place, we keep a scrambled code made from it, so one person cannot report twice.'],
  ['Deleting', 'Open My searches and press Delete my account. Your name, email, list, connected apps and what you asked through them are removed at once. The searches stay public, because nothing in them says who asked.'],
]

const Privacy = () => (
  <Simple title="Privacy">
    <dl className="mt-6 flex max-w-[680px] flex-col gap-5 text-[15px] leading-relaxed">
      {RULES.map(([name, text]) => (
        <div key={name}>
          <dt className="font-bold">{name}</dt>
          <dd className="mt-1 text-soft">{text}</dd>
        </div>
      ))}
    </dl>
  </Simple>
)

/** Something to paste elsewhere, with a button that copies it. */
function Copy({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setDone(true)
      setTimeout(() => setDone(false), 2000)
    } catch {
      // not allowed here. The text can still be selected
    }
  }
  return (
    <div className="mt-3 flex items-center gap-2 rounded-[14px] border border-line bg-card py-1.5 pr-1.5 pl-4">
      <code className="min-w-0 flex-1 text-[14px] break-words select-all">{text}</code>
      <button onClick={copy} className="btn h-11 flex-none" aria-live="polite">{done ? 'Copied' : 'Copy'}</button>
    </div>
  )
}

const ASKS = ['Show me new gold mines in Peru', 'Which saved searches do you have about forests?', 'Find new solar farms in Chile and show me the clearest one, before and after']
const MCP = location.origin + '/mcp'
const JSON_FILE = `{ "mcpServers": { "similar-earth": { "url": "${MCP}" } } }`

// Name, steps, then something to paste. From each app's own documentation, December 2026
const CHATS: [string, ReactNode[], string?][] = [
  ['Claude', [
    <>Open <a className="underline" href="https://claude.ai/customize/connectors" target="_blank" rel="noreferrer">Claude&apos;s connectors page</a>.</>,
    <>Click <b>Add</b>, then <b>Add custom connector</b>.</>,
    <>Paste the address, keep <b>OAuth</b> as the sign-in method, and sign in with Google when it asks. On a Team or Enterprise plan, an owner adds it first.</>,
  ]],
  ['ChatGPT', [
    <>Open <a className="underline" href="https://chatgpt.com/plugins" target="_blank" rel="noreferrer">ChatGPT&apos;s plugins page</a> on the web. OpenAI offers this on Business, Enterprise and Edu plans, and an admin may have to do it.</>,
    <>Click the plus button, then <b>Add custom MCP server</b>.</>,
    <>Paste the address as the <b>Server URL</b>, choose <b>OAuth</b>, then <b>Create as a plugin</b>.</>,
    <>Install it, sign in with Google, start a new chat, type <b>@</b> and pick it.</>,
  ]],
  ['Mistral Vibe (Le Chat)', [
    <>Open <b>Connectors</b> and click <b>Add Connector</b>.</>,
    <>Pick the <b>Custom MCP Connector</b> tab and name it <b>similar-earth</b>.</>,
    <>Paste the address as the <b>Server URL</b>, click <b>Connect</b> and sign in with Google.</>,
  ]],
  ['LM Studio, for models on your own computer', [
    <>In the right sidebar, open the <b>Program</b> tab.</>,
    <>Click <b>Install</b>, then <b>Edit mcp.json</b>, and add this. Your browser opens to sign in.</>,
  ], JSON_FILE],
  ['LibreChat', [
    <>In the <b>MCP Servers</b> panel, click the plus button.</>,
    <>Give it a name, paste the address and keep <b>Streamable HTTPS</b>.</>,
    <>Under <b>Method</b> choose <b>None (Auto-detect)</b>, tick that you trust it, then click <b>Create</b> and sign in with Google.</>,
  ]],
]
const TOOLS: [string, ReactNode[], string?][] = [
  ['Claude Code', [], `claude mcp add --transport http similar-earth ${MCP} && claude mcp login similar-earth`],
  ['Codex', [], `codex mcp add similar-earth --url ${MCP} && codex mcp login similar-earth`],
  ['Gemini CLI', [<>Run this, then type <code>/mcp auth similar-earth</code> inside Gemini CLI to sign in.</>], `gemini mcp add --transport http similar-earth ${MCP}`],
  ['opencode', [], `opencode mcp add similar-earth --url ${MCP} && opencode mcp auth similar-earth`],
  ['Grok Build (Cursor)', [<>Add this to <code>~/.cursor/mcp.json</code>, and sign in when it asks.</>], JSON_FILE],
  ['Goose', [], `goose session --with-streamable-http-extension "${MCP}"`],
  ['VS Code', [<>Run <b>MCP: Add Server</b> from the Command Palette.</>, <>Choose <b>HTTP</b>, paste the address, and sign in when it asks.</>]],
]

const Apps = ({ list, open }: { list: typeof CHATS; open?: string }) => (
  <div className="mt-3 border-t border-line">
    {list.map(([name, steps, paste]) => (
      <details key={name} open={name === open} className="group border-b border-line">
        <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 py-2 font-semibold [&::-webkit-details-marker]:hidden">
          {name}
          <span aria-hidden="true" className="text-xl leading-none text-soft group-open:rotate-45">+</span>
        </summary>
        <div className="pb-5">
          {steps.length === 1 && <p>{steps[0]}</p>}
          {steps.length > 1 && <ol className="flex list-decimal flex-col gap-1.5 pl-5">{steps.map((x, i) => <li key={i}>{x}</li>)}</ol>}
          {paste && <Copy text={paste} />}
        </div>
      </details>
    ))}
  </div>
)

/** How to use the searches from Claude and other assistants. The other side is change/connector.py. */
const Connect = () => (
  <Simple title="Similar Earth MCP connector">
    <div className="mt-3 flex max-w-[680px] flex-col gap-9 text-[15px] leading-relaxed">
      <section>
        <p className="text-soft">
          Use our saved searches inside Claude, ChatGPT and other apps. Ask about places that changed, and get the places, their pictures before and after, and links. Free. You sign in with Google when you connect it.
        </p>
        <h2 className="mt-7 text-lg font-bold">The address</h2>
        <Copy text={MCP} />
      </section>
      <section>
        <h2 className="text-lg font-bold">Add it to your app</h2>
        <Apps list={CHATS} open="Claude" />
      </section>
      <section>
        <h2 className="text-lg font-bold">Then ask</h2>
        <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-5">
          {ASKS.map((x) => <li key={x}>{x}</li>)}
        </ul>
      </section>
      <section>
        <h2 className="text-lg font-bold">For developers</h2>
        <Apps list={TOOLS} />
        <p className="mt-5">For any other MCP client, use the address with the Streamable HTTP transport. It signs in with OAuth and registers itself, so there is no client ID to fill in. There are three tools:</p>
        <dl className="mt-3 flex flex-col gap-2">
          {[['list_searches', 'every saved search'], ['get_search', 'the places in one search, with coordinates and links'], ['see_place', 'the pictures of one place']].map(([name, what]) => (
            <div key={name}><dt className="inline"><code className="font-semibold">{name}</code></dt> <dd className="inline text-soft">{what}</dd></div>
          ))}
        </dl>
      </section>
      <p className="text-soft">
        The connector reads saved searches. To look for something new, <Link to="?" className="underline">search here</Link>, and your assistant can read the result once it is finished.
      </p>
    </div>
  </Simple>
)

export function App() {
  const a = useAddress()
  const s = a.get('s')
  if (s) return <Found key={s} id={s} place={a.get('p')} map={a.has('map')} />
  const old = a.get('map')
  if (old && old.length > 8) return <OldMap id={old} />
  if (a.has('mine')) return <MySearches />
  const wish = a.get('allow')
  if (wish) return <Allow key={wish} id={wish} />
  if (a.has('connect')) return <Connect />
  if (a.has('privacy')) return <Privacy />
  if (a.has('pick')) return <PickPlace looks={a.has('looks')} />
  return <Ask key={a.get('q')} start={a.get('q') ?? ''} looks={a.has('looks')} />
}
