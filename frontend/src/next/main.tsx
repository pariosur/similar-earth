import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './next.css'
import { App } from './App'

// Counts visits, without cookies. Only on our own address, so a copy of this project does not add to our numbers.
if (location.hostname === 'similar.earth') {
  const s = document.createElement('script')
  s.type = 'module'
  s.src = 'https://static.cloudflareinsights.com/beacon.min.js'
  s.dataset.cfBeacon = '{"token": "a7d9572b645b4199afa8473095d35988"}'
  document.head.append(s)
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
