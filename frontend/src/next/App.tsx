import { lazy, Suspense, useEffect, useRef, useState, type FormEvent, type PointerEvent, type ReactNode } from 'react'
import { useIsMobile } from '../hooks/useIsMobile'
import { allow, ask, disconnect, find, flag, go, more, oldMap, near, picture, saved, signOut, spotPicture, spots, useAddress, useMe, useSearch, wants, type Place, type Reply, type Saved, type Search } from './api'
import { GoogleButton } from './GoogleButton'
import type { Dot } from './MapView'
import { LANG, LANGUAGES, say, speak, t } from './say'

const MapView = lazy(() => import('./MapView'))
const FIRST = 2018
const LAST = 2025
const YEARS = Array.from({ length: LAST - FIRST }, (_, i) => FIRST + 1 + i)
/** The year of the "before" picture. For "since 2021" that is 2020. */
const first = (d: { since: number }) => (d.since > FIRST ? d.since - 1 : FIRST)
const KIND = { changed: t`Before and after`, looks: t`Similar places` }

const at = (s: string, more: Record<string, string> = {}) => '?' + new URLSearchParams({ s, ...more })
const point = (p: { lat: number; lon: number }) =>
  `${Math.abs(p.lat).toFixed(2)}°${p.lat < 0 ? t`S` : t`N`}, ${Math.abs(p.lon).toFixed(2)}°${p.lon < 0 ? t`W` : t`E`}`
const where = (p: Pick<Place, 'name' | 'region' | 'country'>) => [p.region, p.country].filter((x) => x && x !== p.name).join(', ')
const warmth = (p: Place) => (p.warmer == null ? '' : Math.abs(p.warmer) < 0.5 ? t`about as warm` : p.warmer < 0 ? t`${Math.abs(p.warmer).toFixed(1)} °C colder` : t`${Math.abs(p.warmer).toFixed(1)} °C warmer`)

const sentence = (x: string) => x[0].toUpperCase() + x.slice(1)

/** Our own sentences with **bold**, `code` and [links](address) in them, so a translation can put those where it needs them. */
const Rich = ({ children }: { children: string }) =>
  children.split(/(\*\*.+?\*\*|`.+?`|\[.+?\]\(.+?\))/).map((x, i) => {
    if (x.startsWith('**')) return <b key={i}>{x.slice(2, -2)}</b>
    if (x.startsWith('`')) return <code key={i}>{x.slice(1, -1)}</code>
    const link = /^\[(.+)\]\((.+)\)$/.exec(x)
    return link ? <a key={i} className="underline" href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a> : x
  })

function Link({ to, tab, ...rest }: { to: string; tab?: boolean; className?: string; children: ReactNode; 'aria-label'?: string; 'aria-current'?: boolean }) {
  return (
    <a
      {...rest}
      draggable={false}
      href={to || '?'}
      target={tab ? '_blank' : undefined}
      onClick={(e) => {
        if (tab || e.metaKey || e.ctrlKey || e.shiftKey) return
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
  globe: 'M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zM2.5 10h15M10 2.5c5 5 5 10 0 15M10 2.5c-5 5-5 10 0 15',
  moon: 'M16.500 11.800A7 7 0 0 1 8.200 3.500a7 7 0 1 0 8.300 8.300z',
}
const Icon = ({ name }: { name: keyof typeof PATHS }) => (
  <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d={PATHS[name]} />
  </svg>
)

/** Our logo, a globe of lines. Each line is a latitude, as thick as its share of land. public/favicon.svg is the same with fewer lines. */
const GLOBE =
  'M19.5 2.95L20.28 2.8L21.06 2.66L21.85 2.56L22.63 2.5L23.41 2.47L24.19 2.49L24.97 2.55L25.75 2.64L26.53 2.77L27.31 2.92L28.09 3.09L28.88 3.27L29.66 3.45L30.44 3.63L31.22 3.79L32 3.93L32.78 4.06L33.56 4.17L34.34 4.26L35.12 4.34L35.91 4.39L36.69 4.44L37.47 4.47L38.25 4.5L39.03 4.52L39.81 4.53L40.59 4.54L41.37 4.54L42.15 4.55L42.94 4.55L43.72 4.55L44.5 4.55L44.5 4.9L43.72 4.9L42.94 4.9L42.15 4.91L41.37 4.91L40.59 4.92L39.81 4.93L39.03 4.94L38.25 4.96L37.47 4.98L36.69 5.01L35.91 5.06L35.12 5.12L34.34 5.19L33.56 5.28L32.78 5.39L32 5.52L31.22 5.67L30.44 5.83L29.66 6L28.88 6.18L28.09 6.36L27.31 6.53L26.53 6.68L25.75 6.81L24.97 6.91L24.19 6.96L23.41 6.98L22.63 6.96L21.85 6.89L21.06 6.79L20.28 6.66L19.5 6.5ZM6.86 13.73L8.43 13.57L10 13.44L11.57 13.34L13.14 13.28L14.71 13.27L16.28 13.3L17.86 13.37L19.43 13.48L21 13.62L22.57 13.79L24.14 13.97L25.71 14.16L27.29 14.35L28.86 14.53L30.43 14.69L32 14.84L33.57 14.97L35.14 15.08L36.71 15.17L38.29 15.24L39.86 15.3L41.43 15.35L43 15.38L44.57 15.4L46.14 15.42L47.72 15.43L49.29 15.44L50.86 15.44L52.43 15.45L54 15.45L55.57 15.45L57.14 15.45L57.14 15.82L55.57 15.82L54 15.82L52.43 15.82L50.86 15.83L49.29 15.83L47.72 15.84L46.14 15.85L44.57 15.87L43 15.89L41.43 15.93L39.86 15.97L38.29 16.03L36.71 16.1L35.14 16.19L33.57 16.3L32 16.43L30.43 16.58L28.86 16.75L27.29 16.93L25.71 17.11L24.14 17.3L22.57 17.48L21 17.65L19.43 17.79L17.86 17.9L16.28 17.97L14.71 18L13.14 17.99L11.57 17.93L10 17.84L8.43 17.7L6.86 17.55ZM4.05 19.9L5.8 19.74L7.55 19.59L9.29 19.45L11.04 19.33L12.79 19.23L14.53 19.16L16.28 19.13L18.03 19.13L19.77 19.17L21.52 19.25L23.27 19.35L25.01 19.48L26.76 19.62L28.51 19.78L30.25 19.93L32 20.09L33.75 20.23L35.49 20.36L37.24 20.48L38.99 20.58L40.73 20.66L42.48 20.73L44.23 20.79L45.97 20.83L47.72 20.86L49.47 20.89L51.21 20.9L52.96 20.92L54.71 20.92L56.45 20.93L58.2 20.93L59.95 20.94L59.95 21.25L58.2 21.25L56.45 21.25L54.71 21.26L52.96 21.27L51.21 21.28L49.47 21.3L47.72 21.32L45.97 21.35L44.23 21.39L42.48 21.45L40.73 21.52L38.99 21.6L37.24 21.7L35.49 21.82L33.75 21.95L32 22.1L30.25 22.25L28.51 22.41L26.76 22.56L25.01 22.7L23.27 22.83L21.52 22.94L19.77 23.01L18.03 23.05L16.28 23.05L14.53 23.02L12.79 22.95L11.04 22.86L9.29 22.73L7.55 22.59L5.8 22.44L4.05 22.28ZM2.5 26.04L4.34 25.94L6.19 25.83L8.03 25.71L9.88 25.59L11.72 25.47L13.56 25.35L15.41 25.24L17.25 25.14L19.09 25.06L20.94 25.01L22.78 24.99L24.63 24.99L26.47 25.03L28.31 25.09L30.16 25.17L32 25.27L33.84 25.39L35.69 25.51L37.53 25.64L39.37 25.76L41.22 25.87L43.06 25.97L44.91 26.07L46.75 26.14L48.59 26.21L50.44 26.26L52.28 26.31L54.12 26.34L55.97 26.37L57.81 26.38L59.66 26.4L61.5 26.41L61.5 26.68L59.66 26.69L57.81 26.71L55.97 26.73L54.12 26.75L52.28 26.78L50.44 26.83L48.59 26.88L46.75 26.95L44.91 27.03L43.06 27.12L41.22 27.22L39.37 27.33L37.53 27.46L35.69 27.58L33.84 27.7L32 27.82L30.16 27.92L28.31 28L26.47 28.06L24.63 28.1L22.78 28.1L20.94 28.08L19.09 28.03L17.25 27.95L15.41 27.85L13.56 27.74L11.72 27.62L9.88 27.5L8.03 27.38L6.19 27.26L4.34 27.15L2.5 27.06ZM2 31.78L3.88 31.75L5.75 31.7L7.63 31.64L9.5 31.57L11.38 31.49L13.25 31.39L15.13 31.29L17 31.17L18.88 31.06L20.75 30.94L22.63 30.83L24.5 30.72L26.38 30.64L28.25 30.57L30.13 30.53L32 30.52L33.88 30.53L35.75 30.57L37.63 30.64L39.5 30.72L41.38 30.83L43.25 30.94L45.13 31.06L47 31.17L48.88 31.29L50.75 31.39L52.63 31.49L54.5 31.57L56.38 31.64L58.25 31.7L60.13 31.75L62 31.78L62 32.22L60.13 32.25L58.25 32.3L56.38 32.36L54.5 32.43L52.63 32.51L50.75 32.61L48.88 32.71L47 32.83L45.13 32.94L43.25 33.06L41.38 33.17L39.5 33.28L37.63 33.36L35.75 33.43L33.88 33.47L32 33.48L30.13 33.47L28.25 33.43L26.38 33.36L24.5 33.28L22.63 33.17L20.75 33.06L18.88 32.94L17 32.83L15.13 32.71L13.25 32.61L11.38 32.51L9.5 32.43L7.63 32.36L5.75 32.3L3.88 32.25L2 32.22ZM2.5 37.33L4.34 37.32L6.19 37.3L8.03 37.29L9.88 37.26L11.72 37.23L13.56 37.19L15.41 37.14L17.25 37.08L19.09 37.01L20.94 36.92L22.78 36.83L24.63 36.72L26.47 36.61L28.31 36.49L30.16 36.38L32 36.27L33.84 36.18L35.69 36.1L37.53 36.04L39.37 36.01L41.22 36.01L43.06 36.03L44.91 36.08L46.75 36.15L48.59 36.24L50.44 36.34L52.28 36.45L54.12 36.57L55.97 36.68L57.81 36.79L59.66 36.89L61.5 36.98L61.5 37.93L59.66 38.02L57.81 38.12L55.97 38.23L54.12 38.34L52.28 38.46L50.44 38.57L48.59 38.67L46.75 38.76L44.91 38.83L43.06 38.88L41.22 38.9L39.37 38.9L37.53 38.87L35.69 38.81L33.84 38.73L32 38.64L30.16 38.53L28.31 38.42L26.47 38.3L24.63 38.19L22.78 38.08L20.94 37.99L19.09 37.9L17.25 37.83L15.41 37.77L13.56 37.72L11.72 37.68L9.88 37.65L8.03 37.62L6.19 37.6L4.34 37.59L2.5 37.58ZM4.05 42.79L5.8 42.79L7.55 42.78L9.29 42.78L11.04 42.77L12.79 42.76L14.53 42.75L16.28 42.73L18.03 42.71L19.77 42.67L21.52 42.63L23.27 42.58L25.01 42.51L26.76 42.43L28.51 42.34L30.25 42.24L32 42.13L33.75 42.01L35.49 41.89L37.24 41.77L38.99 41.66L40.73 41.56L42.48 41.48L44.23 41.42L45.97 41.39L47.72 41.39L49.47 41.41L51.21 41.46L52.96 41.54L54.71 41.63L56.45 41.74L58.2 41.86L59.95 41.98L59.95 43.83L58.2 43.96L56.45 44.07L54.71 44.18L52.96 44.28L51.21 44.36L49.47 44.41L47.72 44.43L45.97 44.43L44.23 44.4L42.48 44.34L40.73 44.26L38.99 44.16L37.24 44.05L35.49 43.93L33.75 43.81L32 43.69L30.25 43.58L28.51 43.48L26.76 43.38L25.01 43.31L23.27 43.24L21.52 43.19L19.77 43.14L18.03 43.11L16.28 43.09L14.53 43.07L12.79 43.05L11.04 43.05L9.29 43.04L7.55 43.03L5.8 43.03L4.05 43.03ZM6.86 48.28L8.43 48.28L10 48.28L11.57 48.28L13.14 48.28L14.71 48.28L16.28 48.27L17.86 48.27L19.43 48.26L21 48.25L22.57 48.23L24.14 48.21L25.71 48.19L27.29 48.16L28.86 48.11L30.43 48.07L32 48.01L33.57 47.94L35.14 47.87L36.71 47.79L38.29 47.7L39.86 47.62L41.43 47.54L43 47.46L44.57 47.4L46.14 47.35L47.72 47.32L49.29 47.3L50.86 47.31L52.43 47.34L54 47.38L55.57 47.44L57.14 47.51L57.14 49.22L55.57 49.29L54 49.35L52.43 49.39L50.86 49.42L49.29 49.42L47.72 49.41L46.14 49.38L44.57 49.33L43 49.26L41.43 49.19L39.86 49.11L38.29 49.02L36.71 48.94L35.14 48.86L33.57 48.79L32 48.72L30.43 48.66L28.86 48.61L27.29 48.57L25.71 48.54L24.14 48.51L22.57 48.49L21 48.48L19.43 48.47L17.86 48.46L16.28 48.46L14.71 48.45L13.14 48.45L11.57 48.45L10 48.45L8.43 48.45L6.86 48.45ZM11.41 53.78L12.7 53.78L13.98 53.78L15.27 53.78L16.56 53.77L17.84 53.77L19.13 53.77L20.42 53.77L21.7 53.77L22.99 53.76L24.28 53.76L25.57 53.75L26.85 53.74L28.14 53.72L29.43 53.71L30.71 53.69L32 53.66L33.29 53.63L34.57 53.59L35.86 53.55L37.15 53.51L38.43 53.47L39.72 53.43L41.01 53.38L42.3 53.35L43.58 53.31L44.87 53.29L46.16 53.28L47.44 53.27L48.73 53.28L50.02 53.29L51.3 53.31L52.59 53.35L52.59 54.29L51.3 54.32L50.02 54.35L48.73 54.36L47.44 54.37L46.16 54.36L44.87 54.35L43.58 54.32L42.3 54.29L41.01 54.25L39.72 54.21L38.43 54.17L37.15 54.12L35.86 54.08L34.57 54.04L33.29 54.01L32 53.98L30.71 53.95L29.43 53.93L28.14 53.91L26.85 53.9L25.57 53.89L24.28 53.88L22.99 53.87L21.7 53.87L20.42 53.87L19.13 53.86L17.84 53.86L16.56 53.86L15.27 53.86L13.98 53.86L12.7 53.86L11.41 53.86ZM19.5 59.07L20.28 59.07L21.06 59.07L21.85 59.07L22.63 59.06L23.41 59.05L24.19 59.04L24.97 59.03L25.75 59.01L26.53 58.98L27.31 58.94L28.09 58.89L28.88 58.82L29.66 58.74L30.44 58.63L31.22 58.5L32 58.36L32.78 58.19L33.56 58L34.34 57.8L35.12 57.59L35.91 57.39L36.69 57.19L37.47 57.01L38.25 56.87L39.03 56.76L39.81 56.69L40.59 56.67L41.37 56.7L42.15 56.77L42.94 56.89L43.72 57.04L44.5 57.22L44.5 61.32L43.72 61.5L42.94 61.65L42.15 61.77L41.37 61.85L40.59 61.88L39.81 61.86L39.03 61.79L38.25 61.68L37.47 61.53L36.69 61.35L35.91 61.16L35.12 60.95L34.34 60.75L33.56 60.55L32.78 60.36L32 60.19L31.22 60.04L30.44 59.91L29.66 59.81L28.88 59.72L28.09 59.66L27.31 59.6L26.53 59.57L25.75 59.54L24.97 59.52L24.19 59.5L23.41 59.49L22.63 59.48L21.85 59.48L21.06 59.48L20.28 59.48L19.5 59.47ZM11.41 7.68L12.7 7.51L13.98 7.38L15.27 7.3L16.56 7.27L17.84 7.3L19.13 7.38L20.42 7.51L21.7 7.68L22.99 7.88L24.28 8.1L25.57 8.33L26.85 8.56L28.14 8.78L29.43 8.99L30.71 9.17L32 9.34L33.29 9.48L34.57 9.59L35.86 9.69L37.15 9.76L38.43 9.82L39.72 9.86L41.01 9.89L42.3 9.91L43.58 9.93L44.87 9.94L46.16 9.95L47.44 9.95L48.73 9.95L50.02 9.96L51.3 9.96L52.59 9.96L52.59 10.41L51.3 10.41L50.02 10.41L48.73 10.41L47.44 10.41L46.16 10.42L44.87 10.43L43.58 10.44L42.3 10.45L41.01 10.47L39.72 10.51L38.43 10.55L37.15 10.6L35.86 10.68L34.57 10.77L33.29 10.89L32 11.03L30.71 11.19L29.43 11.38L28.14 11.58L26.85 11.81L25.57 12.04L24.28 12.27L22.99 12.49L21.7 12.69L20.42 12.86L19.13 12.98L17.84 13.06L16.56 13.09L15.27 13.06L13.98 12.98L12.7 12.85L11.41 12.69Z'
const Logo = () => (
  <Link to="" className="flex h-11 items-center gap-2 font-logo text-[20.5px] leading-none font-medium tracking-[-0.02em] whitespace-nowrap">
    <svg aria-hidden="true" width="35.2" height="35.2" viewBox="0 0 64 64" fill="currentColor" className="flex-none">
      <path d={GLOBE} />
    </svg>
    <span className="translate-y-[1.5px]">similar<span className="text-accent">.earth</span></span>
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
    <button onClick={pick} aria-label={dark ? t`Use light mode` : t`Use dark mode`} className="flex size-11 flex-none items-center justify-center rounded-full hover:bg-fg/10">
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
      {me?.email ? t`My searches` : t`Sign in`}
    </Link>
    </span>
  )
}

/** What a language calls itself, such as "Español". */
const called = (x: string) => sentence(new Intl.DisplayNames(x, { type: 'language' }).of(x) ?? x)

const Credits = () => (
  <footer className="mt-auto flex flex-col gap-x-10 gap-y-3 px-5 py-6 text-[13px] leading-relaxed text-soft md:flex-row md:items-start md:justify-between md:px-8">
    <p>
    {t`Built on AlphaEarth satellite embeddings by Google and Google DeepMind. Pictures: Copernicus Sentinel-2. Example places: ©`}{' '}
    <a className="underline" href="https://www.openstreetmap.org/copyright">{t`OpenStreetMap contributors`}</a>. {t`Place names: GeoNames. Temperatures: Copernicus Climate Change Service, averages for 1991 to 2020.`}{' '}
    <Link to="?connect=1" className="underline">MCP</Link> · <Link to="?privacy=1" className="underline">{t`Privacy`}</Link>
    </p>
    <label className="-my-2.5 flex h-11 w-fit flex-none items-center gap-1.5 rounded-lg focus-within:outline-2 focus-within:outline-accent">
      <Icon name="globe" />
      <select aria-label={t`Language`} value={LANG} onChange={(e) => speak(e.target.value)} className="h-11 cursor-pointer bg-transparent text-base text-fg outline-none md:text-[13px]">
        {LANGUAGES.map((x) => <option key={x} value={x} lang={x} className="bg-card">{called(x)}</option>)}
      </select>
    </label>
  </footer>
)

const Warning = () => (
  <p className="text-[13px] leading-snug text-soft">
    {t`Found with AlphaEarth, Google's satellite model, then checked in pictures by a vision model. Nobody has visited these places, so expect some mistakes.`}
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
      {ready && !state.ok && <span className="absolute inset-0 flex items-center justify-center bg-card p-2 text-center text-xs text-soft">{t`No clear picture`}</span>}
    </span>
  )
}

/** Turns the front page to one of its two sides. In the address, so the back button returns to the same side. Not a new step in the history. */
function turn(looks: boolean) {
  const a = new URLSearchParams(location.search)
  if (looks) a.set('looks', '1')
  else a.delete('looks')
  history.replaceState(history.state, '', a.size ? `?${a}` : location.pathname)
  dispatchEvent(new PopStateEvent('popstate'))
}

/** Sends a question and opens the search it leads to. */
function useAsk(inChat = false) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [reply, setReply] = useState<Reply | null>(null)
  const [finding, setFinding] = useState('')
  const send = async (q: Parameters<typeof ask>[0]) => {
    setBusy(true)
    setError('')
    setReply(null)
    setFinding('')
    try {
      const r = await ask(q)
      if ('id' in r && inChat && (r.status === 'check' || (r.status === 'running' && r.mode === 'changed' && !r.examples.length))) setFinding(r.id)
      else if ('id' in r) go(at(r.id))
      else {
        if (inChat && r.mode) turn(r.mode === 'looks') // they may have typed it on the other side
        setReply(r)
      }
    } catch (e) {
      setError((e as Error).message)
    }
    setBusy(false)
  }
  return { busy, error, reply, send, finding }
}

function SignInFirst({ message, done }: { message: string; done: () => void }) {
  const me = useMe()
  return (
    <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
      <p className="mb-4 font-semibold">{message}</p>
      {me && <GoogleButton client={me.client} done={done} />}
      <p className="mt-4 text-[13px] text-soft">{t`Your search starts as soon as you are signed in. Opening saved searches is always free.`}</p>
    </div>
  )
}

/** What the agent says back, with buttons when it asks something. */
function Answer({ error, reply, pick, start }: { error: string; reply: Reply | null; pick: (option: string) => void; start: (go: string, spot?: number) => void }) {
  if (!reply) return error ? <p role="alert" className="mt-4 text-[15px]">{error}</p> : null
  if (reply.status === 'confirm')
    return (
      <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
        <p className="text-[13px] font-bold tracking-wide text-accent uppercase">{t`Is this right?`}</p>
        <p className="mt-1 text-lg font-bold">{reply.title}</p>
        <p className="mt-1 text-[15px] text-soft">{t`We will look for: ${reply.message}`}</p>
        <button className="btn btn-main mt-4 w-full md:w-auto md:px-8" onClick={() => start(reply.go!)}>
          {t`Yes, find examples of it`}
        </button>
        {reply.options.length > 0 && (
          <>
            <p className="mt-4 text-[13px] text-soft">{t`Or search a smaller area`}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {reply.options.map((o) => (
                <button key={o} className="btn h-auto min-h-11 py-2" onClick={() => pick(o)}>
                  {o}
                </button>
              ))}
            </div>
          </>
        )}
        <p className="mt-4 text-[13px] text-soft">{t`Not what you meant? Change the words above and search again. Results are public.`}</p>
      </div>
    )
  if (reply.status === 'choose') return <Choose key={reply.go} reply={reply} start={start} />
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
      {reply.status === 'ask' && reply.options.length > 0 && !reply.lat && <p className="mt-3 text-[13px] text-soft">{t`Something else? Add it to your words above.`}</p>}
      {reply.around && (
        <Link to={`?${new URLSearchParams({ q: new URLSearchParams(location.search).get('q') ?? '', looks: '1', pick: '1', go: reply.go!, at: reply.around.join() })}`} className="btn btn-main mt-4 md:w-fit md:px-6">
          <Icon name="pin" />
          {t`I know a field, show it on the map`}
        </Link>
      )}
    </div>
  )
}

/** "Similar places" compares everything with one place, so the person picks it from pictures. */
function Choose({ reply, start }: { reply: Reply; start: (go: string, spot?: number) => void }) {
  const [names, setNames] = useState<string[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void spots(reply.go!).then(setNames, (e: Error) => setError(e.message)), [reply.go])
  if (!names)
    return (
      <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
        <p className="text-lg font-bold">{reply.title}</p>
        {error ? (
          <p role="alert" className="mt-1 text-[15px]">{error}</p>
        ) : (
          <>
            <p className="mt-1 text-[15px] text-soft">{t`Getting satellite pictures of ${reply.trying!.slice(0, 3).join('; ')} and others, so you can pick one. About 10 seconds.`}</p>
            <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
              {[0, 1, 2, 3].map((i) => <span key={i} className="aspect-square animate-pulse rounded-xl bg-fg/10" />)}
            </div>
          </>
        )}
      </div>
    )
  if (!names.length)
    return (
      <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
        <p className="font-semibold">{t`We could not find a clear picture of that. Name a place that looks like it, or pick one on the map below.`}</p>
      </div>
    )
    return (
      <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
        <p className="text-lg font-bold">{reply.title}</p>
        <p className="mt-1 text-[15px] text-soft">{names.length > 1 ? t`Which one is closest to what you have in mind? We will look for places like it.` : t`Is this what you have in mind? We will look for places like it.`}</p>
        <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
          {names.map((name, i) => (
            <button key={i} className="group flex flex-col text-left" onClick={() => start(reply.go!, i)}>
              <Picture src={spotPicture(reply.go!, i)} alt="" className="w-full rounded-xl group-hover:outline-3 group-hover:outline-offset-2 group-hover:outline-accent" />
              <span className="mt-1.5 text-sm leading-snug font-semibold group-hover:underline">{name}</span>
            </button>
          ))}
        </div>
        <p className="mt-4 text-[13px] text-soft">
          {t`None of these? Name another place above, or pick one on the map below.`}
        </p>
      </div>
    )
}

/** A change search learns from known places. It stops here until the person has seen them, because every result follows from them. */
function Examples({ d }: { d: Search }) {
  const [out, setOut] = useState<string[]>([])
  const { busy, error, reply, send } = useAsk()
  const left = d.examples.length - out.length
  const flip = (e: string) => setOut(out.includes(e) ? out.filter((x) => x !== e) : [...out, e])
  const start = () => send({ go: d.id, agree: true, leave_out: out })
  return (
    <section className="rounded-[14px] bg-card p-4 text-left md:p-5">
      <p className="text-[13px] font-bold tracking-wide text-accent uppercase">{t`Are these right?`}</p>
      <p className="mt-1 text-lg font-bold">{d.title}</p>
      <p className="mt-1 text-[15px] text-soft">
        {d.examples.length === 1 ? t`We found this known place and will look for others that changed the same way.` : t`We found these ${d.examples.length} known places and will look for others that changed the same way.`}{' '}
        {t`Slide across a picture to compare ${FIRST} with ${LAST}, and take out any that are not what you mean.`}
      </p>
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-3 md:gap-4">
        {d.examples.map((e) => {
          const gone = out.includes(e.place)
          return (
            <div key={e.place} className="flex flex-col">
              <div className={gone ? 'opacity-30' : ''}>
                <Compare d={d} p={e} line={HALF} />
              </div>
              <p className="mt-1.5 text-sm leading-snug font-semibold">{e.name || point(e)}</p>
              <p className="text-xs text-soft">{where(e)}</p>
              <button className="mt-0.5 flex h-11 w-fit items-center text-[13px] font-semibold underline" aria-pressed={gone} aria-label={`${gone ? t`Put back` : t`Take out`} ${e.name || point(e)}`} onClick={() => flip(e.place)}>
                {gone ? t`Put back` : t`Take out`}
              </button>
            </div>
          )
        })}
      </div>
      <button className="btn btn-main mt-3 w-full md:w-auto md:px-8" disabled={busy || !left} onClick={start}>
        {!left ? t`Keep at least one` : left === 1 ? t`Yes, search with this one. About a minute` : t`Yes, search with these ${left}. About a minute`}
      </button>
      <p className="mt-3 text-[13px] text-soft">
        {t`None of them?`} <Link to={'?' + new URLSearchParams({ q: d.title })} className="underline">{t`Describe it in other words`}</Link>.
      </p>
      <Answer error={error} reply={reply} pick={() => {}} start={start} />
    </section>
  )
}

/** The part of a change search that happens in the chat: finding the examples, and asking if they are right. */
function Finding({ id }: { id: string }) {
  const { d, error } = useSearch(id)
  const on = d && (d.status === 'done' || (d.status === 'running' && d.examples.length > 0)) // somebody else already said yes
  useEffect(() => {
    if (on) go(at(id))
  }, [on, id])
  if (d?.status === 'check') return <div className="mt-4"><Examples d={d} /></div>
  if (d?.status === 'none' || d?.status === 'failed') return <p role="alert" className="mt-4 rounded-[14px] bg-card p-4 text-[15px]">{d.note || t`Try a bigger area, or describe the change in other words.`}</p>
  return (
    <div className="mt-4 rounded-[14px] bg-card p-4 md:p-5">
      <p className="text-lg font-bold">{d?.title ?? t`Starting`}</p>
      <p className="mt-1 flex items-center gap-2.5 text-[15px] text-soft">
        <span className="size-3 flex-none animate-pulse rounded-full bg-accent" />
        {error || (d && d.step !== 'Starting' ? say(d.step) : t`Looking for known places where this happened`)}
      </p>
      <p className="mt-2 text-[13px] text-soft">{t`This takes about a minute. Then you say which ones are right, and the search starts.`}</p>
    </div>
  )
}

/** A saved search. A change has the same slider as its results. */
const STATE = { running: t`Still running`, check: t`Waiting for your yes`, done: t`Nothing to show`, none: t`Found nothing`, failed: t`Something went wrong` }

const HALF: Line = { x: 50 }

function Tile({ x, tab }: { x: Saved; tab?: boolean }) {
  const shape = 'aspect-[4/3]!'
  return (
    <Link to={at(x.id)} tab={tab} className="group flex flex-col">
      {!x.cover && <span className="flex aspect-[4/3] items-center justify-center rounded-xl bg-card p-3 text-center text-sm text-soft">{STATE[x.status]}</span>}
      {x.cover && (x.mode === 'changed' ? <Compare d={x} p={{ place: x.cover, name: '' }} line={HALF} shape={shape} /> : <Picture src={picture(x.id, x.cover, LAST)} alt="" className={`rounded-xl ${shape}`} />)}
      <span className="mt-2 text-sm leading-snug font-semibold group-hover:underline md:text-[15px]">{x.title}</span>
    </Link>
  )
}

const WAYS = [
  { text: KIND.changed, title: t`See what changed on Earth`, hint: t`New mines, lost forest, growing cities. Name a change and a place, and see it in 2018 and 2025.`, try: t`New solar farms in Chile` },
  { text: KIND.looks, title: t`Find places that look alike`, hint: t`Name a place you know, and see where else on Earth looks like it.`, try: t`Places like Tuscany, but warmer` },
]

/** For people whose browser is in a language the page does not have, so they do not translate their question first. */
const TONGUE = {
  es: 'Pregunta en español o en cualquier idioma.', pt: 'Pergunte em português ou em qualquer idioma.', fr: 'Posez votre question en français ou dans toute autre langue.',
  de: 'Frag auf Deutsch oder in jeder anderen Sprache.', it: 'Chiedi in italiano o in qualsiasi lingua.', nl: 'Vraag het in het Nederlands of in elke andere taal.',
  pl: 'Zapytaj po polsku lub w dowolnym języku.', tr: 'Türkçe veya istediğiniz dilde sorun.', id: 'Tanyakan dalam bahasa Indonesia atau bahasa apa pun.',
  ru: 'Спрашивайте на русском или на любом языке.', uk: 'Запитуйте українською або будь-якою мовою.', ar: 'اسأل بالعربية أو بأي لغة.', hi: 'हिन्दी या किसी भी भाषा में पूछें।',
  ja: '日本語でも、どの言語でも質問できます。', ko: '한국어나 다른 언어로 질문하세요.', zh: '可以用中文或任何语言提问。',
}[navigator.language.slice(0, 2) === LANG ? '' : navigator.language.slice(0, 2)]

function Ask({ start, looks }: { start: string; looks: boolean }) {
  const [text, setText] = useState(start)
  const [list, setList] = useState<Saved[]>([])
  const [all, setAll] = useState(false)
  const { busy, error, reply, send, finding } = useAsk(true)
  useEffect(() => {
    document.title = 'Similar Earth'
    saved().then(setList, () => {})
  }, [])
  const mine = list.filter((x) => (x.mode === 'looks') === looks)
  const home = mine.filter((x) => x.home != null).sort((a, b) => a.home! - b.home!)
  const other = mine.filter((x) => x.home == null)
  const way = WAYS[looks ? 1 : 0]
  const pick = (to: boolean) => {
    turn(to)
    setAll(false)
  }
  const group = (title: string, items: Saved[]) =>
    items.length > 0 && (
      <section>
        <h2 className="mt-7 mb-3 text-lg font-bold md:mt-9 md:mb-4 md:text-xl">{title}</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">{items.map((x) => <Tile key={x.id} x={x} />)}</div>
      </section>
    )
  const pickAnswer = (o: string) => {
    if (reply?.status === 'refuse') {
      setText(o) // a whole question that does work
      return send({ question: o })
    }
    const question = `${text} (${o})`
    if (reply?.status === 'ask') setText(question)
    send({ question, looks, sure: reply?.status === 'confirm' })
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length < 3) return
    history.replaceState(history.state, '', '?' + new URLSearchParams({ q: text, ...(looks && { looks: '1' }) })) // a reload keeps the words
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
          <h1 className="text-[30px] leading-[1.2] font-bold tracking-tight text-balance md:text-[46px] md:leading-[1.12]">{way.title}</h1>
          <div className="mt-4 grid grid-cols-2 gap-1.5 rounded-[18px] bg-card p-1.5 md:mx-auto md:mt-5 md:max-w-[640px]" role="group" aria-label={t`What to find`}>
            {WAYS.map((w, i) => (
              <button key={w.text} aria-pressed={looks === !!i} onClick={() => pick(!!i)} className={`h-14 rounded-[13px] px-1 text-[17px] font-bold tracking-tight max-[380px]:text-[15px] md:h-[68px] md:text-[28px] ${looks === !!i ? 'bg-sand text-night' : 'hover:bg-fg/10'}`}>
                {w.text}
              </button>
            ))}
          </div>
          <p className="mt-4 mb-4 text-[15px] text-soft md:mb-6 md:text-[17px]" aria-live="polite">
            {way.hint} <span lang={TONGUE ? navigator.language : LANG}>{TONGUE ?? t`Ask in any language.`}</span>
          </p>
        <form onSubmit={submit} className="flex h-14 items-center gap-2 rounded-full border border-line bg-card pr-1.5 pl-5 focus-within:border-accent md:h-16">
          <input
            aria-label={way.hint}
            placeholder={way.try}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            className="h-11 min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-fg/65 md:text-[17px]"
          />
          <button aria-label={t`Search`} disabled={busy} className="flex size-11 flex-none items-center justify-center rounded-full bg-sand text-night disabled:animate-pulse md:size-[52px]">
            <Icon name="go" />
          </button>
        </form>
        <div aria-live="polite" className="text-left">
          {busy && (
            <p className="mt-4 flex items-center gap-2.5 text-[15px] text-soft">
              <span className="size-3 flex-none animate-pulse rounded-full bg-accent" />
              {t`Reading your question. This takes a few seconds.`}
            </p>
          )}
          <Answer error={error} reply={reply} pick={pickAnswer} start={(id, spot) => send({ go: id, spot })} />
          {finding && <Finding key={finding} id={finding} />}
        </div>
          {!reply?.around && (
            <Link to={looks ? '?pick=1&looks=1' : '?pick=1'} className="btn mt-3 hover:bg-fg/10 md:mx-auto md:mt-4 md:w-fit md:px-6">
              <Icon name="pin" />
              {t`Or pick a place on the map`}
            </Link>
          )}
        </div>
        {group(t`Try one of these`, home)}
        {all && group(t`More searches`, other)}
        {!all && other.length > 0 && (
          <button className="btn mt-6 md:mx-auto md:w-fit md:px-8" onClick={() => setAll(true)}>
            {t`Show ${other.length} more`}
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
      <Link to={back} aria-label={t`Back`} className="-ml-3 flex size-11 flex-none items-center justify-center md:hidden">
        <Icon name="back" />
      </Link>
      <Link to={'?' + new URLSearchParams({ q: title })} aria-label={t`Change the search: ${title}`} className="h-11 max-w-[620px] min-w-0 flex-1 truncate rounded-full border border-fg/15 bg-card px-4 text-sm leading-[42px]">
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

/** Something to look at while a search runs: the places it learns from, and searches that are done. */
function Meanwhile({ d }: { d: Search }) {
  const [list, setList] = useState<Saved[]>([])
  useEffect(() => void saved().then(setList, () => {}), [])
  const looks = d.mode === 'looks'
  // others each time, but the same ones for as long as this search is open
  const from = [...d.id].reduce((n, c) => n + c.charCodeAt(0), 0)
  const done = list.filter((x) => x.home != null && x.mode === d.mode && x.id !== d.id)
  const some = done.map((_, i) => done[(from + i) % done.length]).slice(0, 4)
  return (
    <>
      {looks && d.examples[0] && !d.places.length && (
        <section>
          <h2 className="mb-3 text-lg font-bold">{t`The place we compare with`}</h2>
          <Picture src={picture(d.id, d.examples[0].place, LAST)} alt={d.examples[0].name} className="max-w-[420px] rounded-xl" />
          <p className="mt-1.5 text-sm leading-snug font-semibold">{d.examples[0].name}</p>
        </section>
      )}
      {!looks && d.examples.length > 0 && (
        <section>
          <h2 className="text-lg font-bold">{t`What it is learning from`}</h2>
          <p className="mt-1 mb-3 text-[13px] text-soft">{t`Known places where this already happened. The search looks for others that changed the same way. Slide across a picture to compare.`}</p>
          <div className={GRID}>
            {d.examples.map((e) => (
              <div key={e.place}>
                <Compare d={d} p={e} line={HALF} />
                <p className="mt-1.5 text-sm leading-snug font-semibold">{e.name || point(e)}</p>
                <p className="text-xs text-soft">{where(e)}</p>
              </div>
            ))}
          </div>
        </section>
      )}
      {some.length > 0 && !d.places.length && (
        <section>
          <h2 className="text-lg font-bold">{t`While you wait, look at these`}</h2>
          <p className="mt-1 mb-3 text-[13px] text-soft">{t`These open in a new tab. Yours keeps running here.`}</p>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">{some.map((x) => <Tile key={x.id} x={x} tab />)}</div>
        </section>
      )}
    </>
  )
}

function Working({ d }: { d: Search }) {
  const found = d.examples.length > 0
  const checking = found && d.step.startsWith('Checked')
  const { seconds = 0, left = 0 } = d
  const row = (state: 'done' | 'now' | 'next', text: string) => (
    <li className={`flex items-center gap-2.5 ${state === 'next' ? 'text-fg/60' : ''}`} aria-current={state === 'now' ? 'step' : undefined}>
      {state === 'done' ? <span className="text-accent"><Icon name="done" /></span> : <span className={`m-1 size-3 flex-none rounded-full ${state === 'now' ? 'animate-pulse bg-accent' : 'border border-fg/40'}`} />}
      {text}
    </li>
  )
  return (
    <section className="flex flex-col gap-4 rounded-[14px] bg-card p-4 md:p-5">
      <div>
        <div className="flex justify-between gap-3 text-[15px]">
          <p className="font-bold">{t`Your search is running`}</p>
          <p className="text-soft">{seconds > 200 ? t`Taking longer than usual` : left > 90 ? t`About 2 minutes left` : left > 45 ? t`About 1 minute left` : t`Less than a minute left`}</p>
        </div>
        <div role="progressbar" aria-label={t`Search progress`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((100 * seconds) / (seconds + left || 1))} className="mt-2.5 h-2 overflow-hidden rounded-full bg-fg/10">
          <div className="h-full rounded-full bg-accent transition-[width] duration-[2s] ease-linear" style={{ width: `${Math.max(3, (100 * seconds) / (seconds + left || 1))}%` }} />
        </div>
      </div>
      <ol aria-live="polite" className="flex flex-col gap-2 text-[15px] font-semibold">
        {row(found ? 'done' : 'now', found ? t`Found ${d.examples.length} real examples to learn from` : d.step === 'Starting' ? t`Looking for real examples` : say(d.step))}
        {row(checking ? 'done' : found ? 'now' : 'next', t`Search the satellite data for places that changed the same way`)}
        {row(checking ? 'now' : 'next', checking ? t`${say(d.step)}, ${d.places.length} look right so far` : t`Check each place in before and after pictures`)}
      </ol>
      <p className="text-[13px] text-soft">{t`You can reload or close this page. The search keeps running, and this link will show the results.`}</p>
    </section>
  )
}

const HIDDEN = 'not-a-match'
const hidden = (): string[] => JSON.parse(localStorage.getItem(HIDDEN) ?? '[]')

/** Where the line starts, in percent. A new object puts every line back, even when the number is the same. */
type Line = { x: number }

function YearSwitch({ line, set, from, year = LAST }: { line: Line; set: (l: Line) => void; from: number; year?: number }) {
  return (
    <div className="flex w-full gap-1 rounded-[14px] bg-card p-1 md:w-72" role="group" aria-label={t`Which year to show`}>
      {([[100, String(from)], [50, t`Both`], [0, String(year)]] as const).map(([x, text]) => (
        <button key={x} aria-pressed={x === line.x} onClick={() => set({ x })} className={`h-11 flex-1 rounded-[10px] text-sm font-bold ${x === line.x ? 'bg-sand text-night' : 'hover:bg-fg/10'}`}>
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
      <Picture src={picture(d.id, p.place, year)} alt={p.name && t`${p.name} in ${year}`} className={shape} />
      <span className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - x}% 0 0)` }}>
        <Picture src={picture(d.id, p.place, first(d))} alt={p.name && t`The same place in ${first(d)}`} className={shape} />
      </span>
      {x > 0 && x < 100 && <span className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_4px_#000]" style={{ left: `${x}%` }} />}
      {x > 25 && <span className="year bottom-2 left-2">{first(d)}</span>}
      {x < 75 && <span className="year right-2 bottom-2">{year}</span>}
    </span>
  )
}

function Card({ d, p, n, line, to, open }: { d: Search; p: Place; n?: number; line: Line; to: string; open: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (open) box.current?.scrollIntoView({ block: 'nearest' }) // the arrow keys can reach a tile that is off the screen
  }, [open])
  return (
    <div ref={box} className="scroll-my-5">
    <Link to={to} aria-current={open} className={`flex flex-col rounded-xl ${open ? 'outline-3 outline-offset-4 outline-accent' : ''}`}>
      <span className="relative">
        {d.mode === 'changed' ? <Compare d={d} p={p} line={line} /> : <Picture src={picture(d.id, p.place, LAST)} alt={p.name} className="rounded-xl" />}
        {n && <span className="number pointer-events-none absolute top-2 left-2">{n}</span>}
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
        {t`New since`}
        <select value={d.since} disabled={busy || d.status === 'running'} onChange={(e) => send({ of: d.id, since: Number(e.target.value) })} className="h-11 rounded-[10px] border border-line bg-card px-3 text-base disabled:opacity-60 md:text-sm">
          {[FIRST, ...YEARS.slice(1)].map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
      </label>
      <Answer error={error} reply={reply} pick={() => {}} start={(id) => send({ go: id })} />
    </div>
  )
}

/** The places a change search learned from. It skips them, so without this a search for something rare would hide most of its answer. */
const known = (d: Search): Place[] => (d.mode === 'changed' && d.status === 'done' ? d.examples.map((e) => ({ ...e, change: '', warmer: null })) : [])

function Results({ d, set, map, p: open }: { d: Search; set: (d: Search) => void; map: boolean; p?: Place }) {
  const phone = useIsMobile()
  const [country, setCountry] = useState('')
  const [line, setLine] = useState<Line>({ x: 50 })
  const [error, setError] = useState('')
  const [all, setAll] = useState(false)
  const places = d.places.map((p, i) => ({ p, n: i + 1 })).filter(({ p }) => !hidden().includes(p.place))
  const countries = [...new Set([...places.map(({ p }) => p), ...known(d)].map((p) => p.country))]
  const here = places.filter(({ p }) => !country || p.country === country)
  const older = here.filter(({ p }) => p.old)
  const shown = here.filter(({ p }) => !p.old || all || open?.old)
  const start = known(d).filter((p) => !country || p.country === country)
  const example = d.examples[0]
  const looks = d.mode === 'looks'
  const thisOne = t`this one`
  const to = (p?: Place) => at(d.id, { ...(map && { map: '1' }), ...(p && { p: p.place }) })
  const dots: Dot[] = shown.map(({ p, n }) => ({ lat: p.lat, lon: p.lon, number: n, label: `${n}. ${p.name}`, href: to(p) }))
  if (looks) dots.push(...d.examples.map((e) => ({ ...e, label: t`Example: ${e.name}` })))
  dots.push(...start.map((p) => ({ lat: p.lat, lon: p.lon, label: t`Known place: ${p.name}`, href: to(p) })))
  const showMap = dots.length > 0 && (!phone || map)
  const yours = looks && example && (
    <div className="relative">
      <Picture src={picture(d.id, example.place, LAST)} alt={t`Compared with ${example.name}`} className="aspect-[5/2]! rounded-[14px] md:aspect-[16/9]!" />
      <span className="absolute top-3 left-3 rounded-md bg-night/85 text-white px-2.5 py-1 text-[13px] font-bold">{d.examples.length > 1 ? t`One of ${d.examples.length} examples: ${example.name}` : t`Compared with: ${example.name}`}</span>
    </div>
  )
  const detail = open && <Detail d={d} p={open} list={[...shown.map(({ p }) => p), ...start]} to={to} />
  const card = ({ p, n }: { p: Place; n?: number }) => <Card key={p.place} d={d} p={p} n={n} line={line} to={to(p)} open={p === open} />
  const showMore = () => more(d.id).then(set, (e: Error) => setError(e.message))
  return (
    <Page title={d.title} back="">
      <main className="flex flex-col gap-3 px-5 md:gap-5 md:px-8 md:pt-5">
        <h1 className="sr-only">{d.title}</h1>
        <div className="flex flex-col gap-3 md:flex-row md:flex-wrap md:items-center md:gap-6">
          <div className="flex items-center gap-3 rounded-[14px] bg-card p-2.5 md:min-w-[340px]">
            {example && !looks && <Picture src={picture(d.id, example.place, LAST)} alt="" className="w-12 flex-none rounded-[10px]" />}
            <div className="min-w-0 flex-1">
              <div className="tag">{KIND[d.mode]}</div>
              <div className="text-sm leading-snug font-semibold">{looks || d.since > FIRST ? d.title : t`${d.title}, ${FIRST} to ${LAST}`}</div>
            </div>
            <Link to={'?' + new URLSearchParams({ q: d.title, ...(looks && { looks: '1' }) })} className="flex h-11 items-center px-1 text-[13px] font-semibold underline">
              {t`Change`}
            </Link>
          </div>
          {!looks && d.status !== 'check' && <Since d={d} />}
          {countries.length > 1 && (
            <div className="flex gap-2 overflow-x-auto md:flex-wrap" role="group" aria-label={t`Show one country`}>
              {['', ...countries].map((c) => (
                <button key={c} aria-pressed={c === country} onClick={() => setCountry(c)} className={`h-11 flex-none rounded-full border px-3.5 text-[13px] ${c === country ? 'border-sand bg-sand font-bold text-night' : 'border-line font-semibold'}`}>
                  {c || t`All`}
                </button>
              ))}
            </div>
          )}
        </div>
        {d.status === 'check' && <Examples d={d} />}
        {d.status === 'running' && !looks && <Working d={d} />}
        {d.status === 'running' && looks && (
          <p aria-live="polite" className="flex items-center gap-2.5 text-[15px] font-semibold">
            <span className="m-1 size-3 flex-none animate-pulse rounded-full bg-accent" />
            {t`Looking for places like ${example?.name || thisOne}. This takes up to a minute.`}
          </p>
        )}
        {d.status === 'running' && <Meanwhile d={d} />}
        {(d.status === 'none' || d.status === 'failed' || (d.status === 'done' && !shown.length && !start.length)) && (
          <section className="rounded-[14px] bg-card p-4">
            <h2 className="font-semibold">{d.status === 'failed' ? t`This search did not finish` : t`We found no places to show`}</h2>
            <p className="mt-1 mb-4 text-[15px] text-soft">{d.note || t`Try a bigger area, or describe the change in other words.`}</p>
            <Link to={'?' + new URLSearchParams({ q: d.title, ...(looks && { looks: '1' }) })} className="btn btn-main md:w-60">
              {d.status === 'failed' ? t`Try again` : t`Change the search`}
            </Link>
          </section>
        )}
        {(here.length > 0 || start.length > 0) && (
          <>
            <Warning />
            {d.note && <p className="text-[13px] text-soft">{d.note}</p>}
            {d.since > FIRST && (
              <p className="text-[13px] text-soft">{t`Approximately since ${d.since}. Dates come from yearly pictures, with above 70% accuracy in our tests.`}</p>
            )}
            {phone && !map && yours && <div className="sticky top-0 z-10 -mx-5 bg-ink px-5 py-2">{yours}</div>}
            <div className="flex flex-wrap items-start gap-6">
              {!(phone && map) && (
                <div className="flex min-w-0 flex-[3_1_480px] flex-col gap-5">
                  {d.mode === 'changed' && (
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                      <YearSwitch line={line} set={setLine} from={first(d)} />
                      <p className="text-[13px] text-soft">{t`Slide across a picture to compare.`}</p>
                    </div>
                  )}
                  <div className={GRID}>
                    {shown.filter(({ p }) => !p.old).map(card)}
                  </div>
                  {d.more && <button className="btn" onClick={showMore}>{t`Show more`}</button>}
                  {older.length > 0 && d.status !== 'running' && (
                    <>
                      <button className="flex h-11 w-fit items-center text-sm font-semibold underline" aria-expanded={shown.some(({ p }) => p.old)} onClick={() => (open?.old && go(to()), setAll(!shown.some(({ p }) => p.old)))}>
                        {shown.some(({ p }) => p.old)
                          ? older.length === 1 ? t`Hide 1 that looks older` : t`Hide ${older.length} that look older`
                          : older.length === 1 ? t`Show 1 that looks older` : t`Show ${older.length} that look older`}
                      </button>
                      <div className={GRID}>{shown.filter(({ p }) => p.old).map(card)}</div>
                    </>
                  )}
                  {error && <p role="alert" className="text-sm">{error}</p>}
                  {start.length > 0 && (
                    <section className="mt-3 flex flex-col gap-3 border-t border-line pt-5">
                      <div>
                        <h2 className="text-lg font-bold">{t`Known places we started from`}</h2>
                        <p className="text-[13px] text-soft">
                          {start.length === 1
                            ? here.length ? t`The search learned from this one, then looked for others like it.` : t`The search learned from this one, and found no others like it.`
                            : here.length ? t`The search learned from these ${start.length}, then looked for others like them.` : t`The search learned from these ${start.length}, and found no others like them.`}{' '}
                          {d.since > FIRST && (start.length === 1 ? t`We did not check if it is newer than ${d.since}.` : t`We did not check if they are newer than ${d.since}.`)}
                        </p>
                      </div>
                      <div className={GRID}>{start.map((p) => card({ p }))}</div>
                    </section>
                  )}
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
                {map ? t`Back to pictures` : t`Show all on the map`}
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
      <button className="btn btn-main flex-[1.4]" disabled={busy} onClick={() => send({ lat: p.lat, lon: p.lon, changed })}>
        {busy ? t`Looking...` : t`More like this`}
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
  const isKnown = known(d).some((x) => x.place === p.place)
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
          <div className="truncate text-[13px] text-soft">{[i >= 0 && t`${i + 1} of ${list.length}`, where(p), warmth(p)].filter(Boolean).join(' · ')}</div>
        </div>
        {step(i > 0, before, t`Previous place`, <Icon name="back" />)}
        {step(i >= 0 && i < list.length - 1, after, t`Next place`, <span className="rotate-180"><Icon name="back" /></span>)}
        {step(true, to(), t`Close`, <Icon name="close" />)}
      </div>
      {looks ? (
        <div className="grid gap-3 md:grid-cols-2">
          {big(`e${p.like ?? 0}`, d.examples.length > 1 ? t`Example: ${example.name}` : t`Compared with: ${example.name}`)}
          {big(p.place, t`Match`)}
        </div>
      ) : (
        <>
          <Compare d={d} p={p} line={line} year={year} stay />
          <YearSwitch line={line} set={setLine} from={first(d)} year={year} />
          <div className="rounded-[14px] bg-card p-3">
            <h3 className="text-[13px] font-semibold">{t`Compare ${first(d)} with`}</h3>
            <div className="mt-2 flex gap-1" role="group" aria-label={t`Year to compare with ${first(d)}`}>
              {YEARS.filter((y) => y > first(d)).map((y) => (
                <button key={y} aria-pressed={y === year} aria-label={String(y)} onClick={() => setYear(y)} className={`h-11 flex-1 rounded-[10px] text-xs font-bold ${y === year ? 'bg-sand text-night' : 'hover:bg-fg/10'}`}>
                  {`'${y % 100}`}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
      {p.change && (
        <div className="rounded-[14px] bg-card p-3 text-sm leading-snug">
          <div className="tag mb-1">{looks ? t`Why it matches` : t`What the pictures show in ${LAST}`}</div>
          {sentence(p.change)}
        </div>
      )}
      {!looks && example && !isKnown && (
        <div className="flex items-center gap-3 rounded-[14px] bg-card p-3">
          {[FIRST, LAST].map((y) => <Picture key={y} src={picture(d.id, example.place, y)} alt={t`The example in ${y}`} className="w-14 flex-none rounded-lg" />)}
          <div className="min-w-0">
            <div className="tag">{t`An example it learned from`}</div>
            <div className="text-sm leading-snug font-semibold">{example.name || point(example)}</div>
          </div>
        </div>
      )}
      <p className="text-[13px] text-soft">
        {point(p)}. {!looks && (isKnown ? t`The yellow box is 320 m wide. This place was already known, and the search learned from it.` : t`The yellow box is 320 m wide. That is the square that matched.`)}
      </p>
      {phone && <Warning />}
      <div className="flex flex-wrap gap-2.5">
        <MoreLikeThis key={p.place} p={p} changed={!looks} />
        {!isKnown && <button className="btn flex-1" onClick={reject}>{t`Not a match`}</button>}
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
      <Page title={t`Search`} back="">
        <p className="px-5 text-soft md:px-8 md:pt-5">{error || t`Opening...`}</p>
      </Page>
    )
  return <Results d={d} set={set} map={map} p={[...d.places, ...known(d)].find((x) => x.place === place)} />
}

/** field: they asked for a crop, and show us a field of it. */
function PickPlace({ looks, field, from, q }: { looks: boolean; field: string | null; from: string | null; q: string | null }) {
  const [spot, setSpot] = useState<{ lat: number; lon: number } | null>(null)
  const [name, setName] = useState('')
  const [center, setCenter] = useState(() => {
    const [lat, lon] = (from ?? '').split(',').map(parseFloat)
    return Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lat, lon } : undefined
  })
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
      <h1 className="sr-only">{t`Pick a place on the map`}</h1>
      <div className="relative min-h-0 flex-1 md:h-full">
        <Suspense>
          <MapView center={center} onCenter={(lat, lon) => setSpot({ lat, lon })} />
        </Suspense>
        <svg aria-hidden="true" width="44" height="56" viewBox="0 0 44 56" className="pointer-events-none absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-full">
          <path d="M22 54S40 36 40 21a18 18 0 0 0-36 0c0 15 18 33 18 33z" fill="#E3B448" stroke="#12121a" strokeWidth="3" />
          <circle cx="22" cy="21" r="6.500" fill="#12121a" />
        </svg>
        <form onSubmit={search} className="absolute top-4 right-16 left-5 flex gap-2 md:left-8 md:w-[420px]">
          <Link to={looks ? `?${new URLSearchParams({ ...(q && { q }), looks: '1' })}` : ''} aria-label={t`Back`} className="flex size-11 flex-none items-center justify-center rounded-full bg-ink/90">
            <Icon name="back" />
          </Link>
          <input name="town" aria-label={t`Search for a town`} placeholder={t`Search for a town`} onChange={() => setNone(false)} className="h-11 min-w-0 flex-1 rounded-full border border-line bg-ink/90 px-4 text-base placeholder:text-fg/65" />
        </form>
      </div>
      <div className="flex flex-col gap-3 bg-ink p-5 md:absolute md:top-20 md:left-8 md:w-[360px] md:rounded-[18px]">
        <div aria-live="polite">
          <div className="tag">{t`Under the pin`}</div>
          <div className="font-bold">{none ? t`No town by that name` : (spot && name) || t`Move the map to start`}</div>
          {spot && <div className="text-xs text-soft">{point(spot)}</div>}
        </div>
        <p className="text-[13px] text-soft">{field ? t`Move the map until the pin sits on a field you know, and zoom in close. We will look for land like it in the area you asked for.` : t`Move the map until the pin sits on your example, and zoom in close. Changes are from 2018 to 2025.`}</p>
        <div className={`flex gap-3 ${looks ? 'flex-col-reverse' : 'flex-col'}`}>
          {!field && (
            <button className={looks ? 'btn' : 'btn btn-main'} disabled={!spot || busy} onClick={() => spot && send({ ...spot, changed: true })}>
              {t`Find the same change elsewhere`}
            </button>
          )}
          <button className={looks ? 'btn btn-main' : 'btn'} disabled={!spot || busy} onClick={() => spot && send(field ? { ...spot, go: field } : spot)}>
            {t`Find similar places`}
          </button>
        </div>
        <div aria-live="polite">
          {busy && <p className="text-sm text-soft">{t`Looking at this spot...`}</p>}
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
    <Page title={t`Shared map`} back="">
      <p className="px-5 text-soft md:px-8 md:pt-5">{error || t`Opening this map...`}</p>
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

const day = (at: number) => new Date(at * 1000).toLocaleDateString(LANG, { day: 'numeric', month: 'long', year: 'numeric' })

function MySearches() {
  const me = useMe()
  const [sure, setSure] = useState(false)
  const [error, setError] = useState('')
  const leave = (forget: boolean) => signOut(forget).then(() => go(''), (e: Error) => setError(e.message))
  if (!me) return <Simple title={t`My searches`}><p className="mt-4 text-soft">{t`Loading...`}</p></Simple>
  return (
    <Simple title={me.email ? t`My searches` : t`Sign in`}>
      {me.email ? (
        <p className="mt-2 text-[15px] text-soft">
          {t`Signed in as ${me.name || me.email}. ${me.left} of ${me.daily} new searches left today.`}
        </p>
      ) : (
        <section className="mt-4 max-w-[560px] rounded-[14px] bg-card p-4 md:p-5">
          <p className="mb-4 text-[15px]">{t`Get ${me.daily} new searches a day, and find your searches again on any device.`}</p>
          <GoogleButton client={me.client} done={() => {}} />
        </section>
      )}
      {me.searches.length > 0 ? (
        <>
          {!me.email && <h2 className="mt-8 text-lg font-bold">{t`Your searches in this browser`}</h2>}
          <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">{me.searches.map((x) => <Tile key={x.id} x={x} />)}</div>
        </>
      ) : (
        me.email && <p className="mt-6 text-[15px]">{t`Nothing here yet. Searches you start or ask for will show up here.`}</p>
      )}
      {me.apps.length > 0 && (
        <section className="mt-12 max-w-[560px]">
          <h2 className="text-lg font-bold">{t`Connected apps`}</h2>
          <ul className="mt-2 border-t border-line">
            {me.apps.map((x) => (
              <li key={x.id} className="flex items-center justify-between gap-3 border-b border-line py-2 text-[15px]">
                <span className="min-w-0 break-words">{x.name} <span className="text-soft">{t`since ${day(x.at)}`}</span></span>
                <button className="btn h-11 flex-none" onClick={() => disconnect(x.id).catch((e: Error) => setError(e.message))}>{t`Disconnect`}</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {me.email && (
        <section className="mt-12 flex flex-wrap items-center gap-3 border-t border-fg/10 pt-6">
          <button className="btn px-6" onClick={() => leave(false)}>{t`Sign out`}</button>
          {sure ? (
            <>
              <p className="text-[15px]">{t`Delete your account, this list and everything you asked? The searches themselves stay public, without your name.`}</p>
              <button className="btn px-6" onClick={() => leave(true)}>{t`Yes, delete my account`}</button>
              <button className="btn px-6" onClick={() => setSure(false)}>{t`Keep it`}</button>
            </>
          ) : (
            <button className="h-11 px-3 text-sm text-soft underline" onClick={() => setSure(true)}>{t`Delete my account`}</button>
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
  if (error) return <Simple title={t`Connect an app`}><p role="alert" className="mt-4 text-[15px]">{error}</p></Simple>
  if (!app || !me) return <Simple title={t`Connect an app`}><p className="mt-4 text-soft">{t`Loading...`}</p></Simple>
  return (
    <Simple title={t`Connect ${app.app}`}>
      <section className="mt-4 flex max-w-[560px] flex-col gap-4 rounded-[14px] bg-card p-4 text-[15px] leading-relaxed md:p-5">
        <p><b>{app.app}</b> {t`will be able to open the saved searches and their pictures for you, and start new searches. Those count towards your ${me.daily} a day.`}</p>
        <p><Rich>{t`**We keep what you ask through it**, what we answer and the searches it opens or starts, with your account. It shows us what people look for. You can disconnect it, or delete your account and all of this, in My searches.`}</Rich></p>
        {me.email ? (
          <>
            <p className="text-soft">{t`Signed in as ${me.email}. Next you go back to`} <b className="break-all text-fg">{app.to}</b>. {t`If you did not start this, press Cancel.`}</p>
            <div className="flex flex-wrap gap-3">
              <button className="btn btn-main px-8" disabled={busy} onClick={() => answer(true)}>{t`Allow`}</button>
              <button className="btn px-6" disabled={busy} onClick={() => answer(false)}>{t`Cancel`}</button>
            </div>
          </>
        ) : (
          <>
            <p className="text-soft">{t`Sign in first.`}</p>
            <GoogleButton client={me.client} done={() => {}} />
          </>
        )}
      </section>
    </Simple>
  )
}

const RULES = [
  [t`What everybody can see`, t`Every search has a public page with a title written by AI, the places found and the pictures. It never says who asked, and it does not show your exact words.`],
  [t`What we send to others`, t`Your question goes to Google Gemini, which works out what to look for. The search runs on Google Cloud. If you open a map, your browser loads it from Esri, and the lettering of this site comes from Google Fonts.`],
  [t`What you ask`, t`We keep what you type in the search box, what our agent answers and what you pick next, as one visit. We use this to see what people look for and to make the searches better. If you are signed in it is kept with your account. If not, nothing in it says who you are, so please do not type private things.`],
  [t`If you sign in`, t`We keep the account number Google gives us, your name, your email and the list of your searches. We do not get your password. We do not send you email, and we do not sell or share any of this.`],
  [t`If you connect an app`, t`When you use our connector in Claude or another app, we keep what you ask through it, what we answer, the searches it opens or starts and the name of the app, with your account. We use this to see what people look for and to make the searches better. We do not see the rest of your chat. You can disconnect the app in My searches.`],
  [t`Cookies`, t`One cookie, set when you start your first new search or sign in. It keeps you signed in for up to 90 days and counts your searches. No ads.`],
  [t`Counting visits`, t`We count visits with Cloudflare Web Analytics. It uses no cookies and does not store your network address. Our servers also keep a log of the pages opened and the network address, for up to 30 days, to fix problems.`],
  [t`Limits`, t`Your network address is used for one day to limit how many new searches come from the same place without an account. If you report a wrong place, we keep a scrambled code made from it, so one person cannot report twice.`],
  [t`Deleting`, t`Open My searches and press Delete my account. Your name, email, list, connected apps and what you asked, here and through them, are removed at once. The searches stay public, because nothing in them says who asked.`],
]

const Privacy = () => (
  <Simple title={t`Privacy`}>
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
      <button onClick={copy} className="btn h-11 flex-none" aria-live="polite">{done ? t`Copied` : t`Copy`}</button>
    </div>
  )
}

const ASKS = [t`Show me new gold mines in Peru`, t`Which saved searches do you have about forests?`, t`Find new solar farms in Chile and show me the clearest one, before and after`, t`Search for places like the salt flats of Bolivia`]
const MCP = (import.meta.env.DEV ? 'https://similar.earth' : location.origin) + '/mcp' // the dev server has no connector
const JSON_FILE = `{ "mcpServers": { "similar-earth": { "url": "${MCP}" } } }`

// Name, steps, then something to paste. From each app's own documentation, December 2026
const CHATS: [string, string[], string?][] = [
  ['Claude', [
    t`Open [Claude's connectors page](https://claude.ai/customize/connectors).`,
    t`Click **Add**, then **Add custom connector**.`,
    t`Paste the address, keep **OAuth** as the sign-in method, and sign in with Google when it asks. On a Team or Enterprise plan, an owner adds it first.`,
  ]],
  ['ChatGPT', [
    t`Open [ChatGPT's plugins page](https://chatgpt.com/plugins) on the web. OpenAI offers this on Business, Enterprise and Edu plans, and an admin may have to do it.`,
    t`Click the plus button, then **Add custom MCP server**.`,
    t`Paste the address as the **Server URL**, choose **OAuth**, then **Create as a plugin**.`,
    t`Install it, sign in with Google, start a new chat, type **@** and pick it.`,
  ]],
  ['Mistral Vibe (Le Chat)', [
    t`Open **Connectors** and click **Add Connector**.`,
    t`Pick the **Custom MCP Connector** tab and name it **similar-earth**.`,
    t`Paste the address as the **Server URL**, click **Connect** and sign in with Google.`,
  ]],
  [t`LM Studio, for models on your own computer`, [
    t`In the right sidebar, open the **Program** tab.`,
    t`Click **Install**, then **Edit mcp.json**, and add this. Your browser opens to sign in.`,
  ], JSON_FILE],
  ['LibreChat', [
    t`In the **MCP Servers** panel, click the plus button.`,
    t`Give it a name, paste the address and keep **Streamable HTTPS**.`,
    t`Under **Method** choose **None (Auto-detect)**, tick that you trust it, then click **Create** and sign in with Google.`,
  ]],
]
const TOOLS: [string, string[], string?][] = [
  ['Claude Code', [], `claude mcp add --transport http similar-earth ${MCP} && claude mcp login similar-earth`],
  ['Codex', [], `codex mcp add similar-earth --url ${MCP} && codex mcp login similar-earth`],
  ['Gemini CLI', [t`Run this, then type \`/mcp auth similar-earth\` inside Gemini CLI to sign in.`], `gemini mcp add --transport http similar-earth ${MCP}`],
  ['opencode', [], `opencode mcp add similar-earth --url ${MCP} && opencode mcp auth similar-earth`],
  ['Grok Build (Cursor)', [t`Add this to \`~/.cursor/mcp.json\`, and sign in when it asks.`], JSON_FILE],
  ['Goose', [], `goose session --with-streamable-http-extension "${MCP}"`],
  ['VS Code', [t`Run **MCP: Add Server** from the Command Palette.`, t`Choose **HTTP**, paste the address, and sign in when it asks.`]],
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
          {steps.length === 1 && <p><Rich>{steps[0]}</Rich></p>}
          {steps.length > 1 && <ol className="flex list-decimal flex-col gap-1.5 pl-5">{steps.map((x, i) => <li key={i}><Rich>{x}</Rich></li>)}</ol>}
          {paste && <Copy text={paste} />}
        </div>
      </details>
    ))}
  </div>
)

/** How to use the searches from Claude and other assistants. The other side is change/connector.py. */
const Connect = () => (
  <Simple title={t`Similar Earth MCP connector`}>
    <div className="mt-3 flex max-w-[680px] flex-col gap-9 text-[15px] leading-relaxed">
      <section>
        <p className="text-soft">
          {t`Use Similar Earth inside Claude, ChatGPT and other apps. Ask about places that changed, and get the places, their pictures before and after, and links. Free. You sign in with Google when you connect it.`}
        </p>
        <h2 className="mt-7 text-lg font-bold">{t`The address`}</h2>
        <Copy text={MCP} />
      </section>
      <section>
        <h2 className="text-lg font-bold">{t`Add it to your app`}</h2>
        <Apps list={CHATS} open="Claude" />
      </section>
      <section>
        <h2 className="text-lg font-bold">{t`Then ask`}</h2>
        <ul className="mt-2 flex list-disc flex-col gap-1.5 pl-5">
          {ASKS.map((x) => <li key={x}>{x}</li>)}
        </ul>
      </section>
      <section>
        <h2 className="text-lg font-bold">{t`For developers`}</h2>
        <Apps list={TOOLS} />
        <p className="mt-5">{t`For any other MCP client, use the address with the Streamable HTTP transport. It signs in with OAuth and registers itself, so there is no client ID to fill in. There are five tools:`}</p>
        <dl className="mt-3 flex flex-col gap-2">
          {[['list_searches', t`every saved search`], ['plan_search', t`says what a new search would look for`], ['start_search', t`starts it, once you agree`], ['get_search', t`the places in one search, with coordinates and links`], ['see_place', t`the pictures of one place`]].map(([name, what]) => (
            <div key={name}><dt className="inline"><code className="font-semibold">{name}</code></dt> <dd className="inline text-soft">{what}</dd></div>
          ))}
        </dl>
      </section>
      <p className="text-soft">
        {t`Opening saved searches is always free. You get 3 new searches a day, together with the ones you start here on the site. A new search takes one to three minutes, and your assistant first tells you what it will look for.`}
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
  if (a.has('pick')) return <PickPlace looks={a.has('looks')} field={a.get('go')} from={a.get('at')} q={a.get('q')} />
  return <Ask key={history.state?.at} start={a.get('q') ?? ''} looks={a.has('looks')} />
}
