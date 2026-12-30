import { useEffect, useRef } from 'react'

/** How much of each latitude is land, from north to south, from Natural Earth's coastlines. */
const LAND = [0.404, 0.548, 0.429, 0.34, 0.25, 0.233, 0.226, 0.243, 0.14, 0.027, 0.481]
const TOP = Math.max(...LAND)
const RAD = Math.PI / 180

/** The globe after it has turned this many degrees. Each line is a latitude, as thick as its share of land. The gold goes down during one turn and back up during the next. */
function lines(turn: number) {
  const gold = -0.84 * Math.cos((turn * RAD) / 2)
  return LAND.map((land, n) => {
    const v = (2 * n + 1) / LAND.length - 1
    const half = Math.sqrt(1 - v * v) * 30
    const thick = (0.36 + (0.56 * land) / TOP) * 5.45
    const up: string[] = []
    const down: string[] = []
    for (let a = -90; a <= 90; a += 10) {
      // degrees to the nearest of the two thick parts. They are on opposite sides of the globe, and lie further east on each line down
      const far = ((((a - turn - 52 * v) % 180) + 270) % 180) - 90
      const t = Math.max(thick * Math.exp(-((far / 44) ** 2)), 0.82) / 2
      const x = (32 + half * Math.sin(a * RAD)).toFixed(2)
      up.push(`${x} ${(32 + v * 30 - t).toFixed(2)}`)
      down.unshift(`${x} ${(32 + v * 30 + t).toFixed(2)}`)
    }
    return { d: `M${up.join('L')}L${down.join('L')}Z`, fill: `color-mix(in srgb, #E3B448 ${Math.min(100, 115 * Math.exp(-(((v - gold) / 0.2) ** 2))).toFixed()}%, currentColor)` }
  })
}
const START = 180 // the gold is in the middle, as in public/favicon.svg

/** Our logo. It turns once a minute, and stays still for people who ask for less motion. */
export function Swirl({ size }: { size: number }) {
  const svg = useRef<SVGSVGElement>(null)
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    let last = 0
    let turn = START
    const draw = (now: number) => {
      frame = requestAnimationFrame(draw)
      if (now - last < 50) return
      if (last) turn += Math.min(now - last, 200) * 0.006 // no jump after the tab was in the background
      last = now
      lines(turn).forEach(({ d, fill }, n) => {
        const path = svg.current?.children[n] as SVGPathElement | undefined
        path?.setAttribute('d', d)
        path?.style.setProperty('fill', fill)
      })
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [])
  return (
    <svg ref={svg} aria-hidden="true" width={size} height={size} viewBox="0 0 64 64" className="flex-none">
      {lines(START).map(({ d, fill }, n) => <path key={n} d={d} style={{ fill }} />)}
    </svg>
  )
}
