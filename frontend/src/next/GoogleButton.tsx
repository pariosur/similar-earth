import { useEffect, useRef, useState } from 'react'
import { signIn } from './api'
import { LANG, t } from './say'

interface Google {
  accounts: { id: { initialize: (o: { client_id: string; callback: (r: { credential: string }) => void }) => void; renderButton: (el: HTMLElement, o: object) => void } }
}
const google = () => (window as unknown as { google?: Google }).google

/** Google's own button. Their script is only loaded when somebody sees it. */
export function GoogleButton({ client, done }: { client: string; done: () => void }) {
  const box = useRef<HTMLDivElement>(null)
  const after = useRef(done)
  const [error, setError] = useState('')
  useEffect(() => {
    after.current = done
  })
  useEffect(() => {
    if (!client) return
    let live = true
    const show = () => {
      if (!live || !box.current) return
      google()!.accounts.id.initialize({
        client_id: client,
        callback: (r) => signIn(r.credential).then(() => after.current(), (e: Error) => setError(e.message)),
      })
      google()!.accounts.id.renderButton(box.current, { theme: 'outline', size: 'large', shape: 'pill', text: 'continue_with', locale: LANG })
    }
    if (google()) show()
    else {
      const s = document.createElement('script')
      s.src = 'https://accounts.google.com/gsi/client'
      s.onload = show
      s.onerror = () => live && setError(t`Could not reach Google. Check your connection or ad blocker, and reload.`)
      document.head.append(s)
    }
    return () => {
      live = false
    }
  }, [client])
  if (!client) return <p className="text-[15px] text-soft">{t`Sign in is not set up yet.`}</p>
  return (
    <>
      <div ref={box} className="min-h-11 [color-scheme:light]" />
      {error && <p role="alert" className="mt-2 text-[15px]">{error}</p>}
    </>
  )
}
