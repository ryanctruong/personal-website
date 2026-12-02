import { useEffect } from 'react'
import { useLocation } from 'react-router'

let pending = Promise.resolve()
let previousNavigation: string | undefined
let firstNavigation = true

export function VisitTracking() {
  const location = useLocation()
  const pathname = location.pathname === '/' &&
    (location.hash === '#articles' || location.hash.startsWith('#articles/'))
    ? `/articles${location.hash.slice('#articles'.length)}`.replace(/\/$/, '')
    : location.pathname

  useEffect(() => {
    const navigation = `${pathname}${location.search}`
    if (navigation === previousNavigation) return
    previousNavigation = navigation

    const parameters = new URLSearchParams(location.search)
    let referrer: string | undefined
    if (firstNavigation && document.referrer) {
      try {
        const url = new URL(document.referrer)
        if (['http:', 'https:'].includes(url.protocol) && url.origin !== window.location.origin) {
          referrer = url.origin
        }
      } catch {}
    }
    firstNavigation = false
    const payload = {
      landing_page: pathname.slice(0, 512),
      referrer,
      ...Object.fromEntries(
        ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content']
          .map((field) => [field, parameters.get(field)?.slice(0, 200)]),
      ),
    }

    pending = pending.then(async () => {
      try {
        await fetch('/api/visit', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
          signal: AbortSignal.timeout(8000),
        })
      } catch {}
    })
  }, [location.key, pathname, location.search])

  return null
}
