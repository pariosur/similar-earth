import 'maplibre-gl/dist/maplibre-gl.css'
import maplibregl from 'maplibre-gl'
import { useEffect, useRef } from 'react'
import { go } from './api'
import { t } from './say'

export interface Dot {
  lat: number
  lon: number
  label: string
  number?: number
  href?: string
}

const STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    land: {
      type: 'raster',
      tileSize: 256,
      maxzoom: 19,
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
      attribution: 'Imagery © Esri, Maxar, Earthstar Geographics',
    },
    names: {
      type: 'raster',
      tileSize: 256,
      maxzoom: 19,
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}'],
    },
  },
  layers: [
    { id: 'land', type: 'raster', source: 'land' },
    { id: 'names', type: 'raster', source: 'names' },
  ],
}

/** Numbered places on a satellite map. Dots without a number are white. onCenter reports the middle, for picking a place. */
export default function MapView({ dots = [], center, onCenter }: { dots?: Dot[]; center?: { lat: number; lon: number }; onCenter?: (lat: number, lon: number) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map>(null)
  const report = useRef(onCenter)
  useEffect(() => {
    report.current = onCenter
  })

  useEffect(() => {
    let m: maplibregl.Map
    try {
      m = new maplibregl.Map({ container: box.current!, style: STYLE, center: [10, 20], zoom: 1.5, attributionControl: { compact: true } })
    } catch {
      // the map needs WebGL. Without this the error would take the whole page down, pictures included
      box.current!.textContent = t`This browser cannot show the map, because its 3D graphics (WebGL) are off.`
      box.current!.style.padding = '16px'
      return
    }
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.on('moveend', () => {
      const c = m.getCenter().wrap()
      report.current?.(c.lat, c.lng)
    })
    map.current = m
    return () => m.remove()
  }, [])

  useEffect(() => {
    if (center) map.current?.jumpTo({ center: [center.lon, center.lat], zoom: 12 })
  }, [center])

  const key = JSON.stringify(dots)
  useEffect(() => {
    const m = map.current
    const all: Dot[] = JSON.parse(key)
    if (!m || !all.length) return
    const markers = all.map((d) => {
      const el = document.createElement(d.href ? 'a' : 'span')
      el.setAttribute('aria-label', d.label)
      el.title = d.label
      el.className = d.number ? 'number border-2 border-night' : 'block size-3.5 rounded-full bg-white border-[3px] border-night'
      el.textContent = d.number ? String(d.number) : ''
      if (d.href) {
        el.setAttribute('href', d.href)
        el.addEventListener('click', (e) => {
          e.preventDefault()
          go(d.href!)
        })
      }
      return new maplibregl.Marker({ element: el }).setLngLat([d.lon, d.lat]).addTo(m)
    })
    const around = new maplibregl.LngLatBounds()
    all.forEach((d) => around.extend([d.lon, d.lat]))
    m.fitBounds(around, { padding: 48, maxZoom: 12, animate: false })
    return () => markers.forEach((x) => x.remove())
  }, [key])

  return <div ref={box} className="size-full" />
}
