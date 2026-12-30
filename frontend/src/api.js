import { useCallback, useEffect, useRef, useState } from 'react'

const HOSTED = 'https://virtual-fmcg-shop.onrender.com'
export const API_URL = (import.meta.env.VITE_API_URL || (import.meta.env.DEV ? '/api' : HOSTED))
  .replace(/\/$/, '')

function socketUrl() {
  if (API_URL.startsWith('http')) return API_URL.replace(/^http/, 'ws') + '/ws'
  return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`
}

/** Loads a path. Keeps the old data on screen while new data loads, and keeps
 *  trying when the server can't be reached, because free hosting has to wake up. */
export function useApi(path) {
  const [state, setState] = useState({ path: null, data: null, error: null, waking: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!path) return undefined
    const controller = new AbortController()
    let retry
    const slow = setTimeout(() => setState((s) => (s.data ? s : { ...s, waking: true })), 4000)

    const load = async () => {
      let response
      try {
        response = await fetch(API_URL + path, { signal: controller.signal })
        if ([502, 504].includes(response.status)) throw new Error('starting')
      } catch {
        if (controller.signal.aborted) return
        setState((s) => ({ ...s, waking: true }))
        retry = setTimeout(load, 5000)
        return
      }
      clearTimeout(slow)
      const body = await response.json().catch(() => null)
      if (controller.signal.aborted) return
      if (body?.starting) {
        setState((s) => ({ ...s, waking: true }))
        retry = setTimeout(load, 5000)
      } else if (response.ok) {
        setState({ path, data: body, error: null, waking: false })
      } else {
        const detail = typeof body?.detail === 'string' ? body.detail : 'Something went wrong.'
        setState((s) => ({ ...s, error: detail, waking: false }))
      }
    }
    load()
    return () => { controller.abort(); clearTimeout(slow); clearTimeout(retry) }
  }, [path, attempt])

  const reload = useCallback(() => setAttempt((n) => n + 1), [])
  return { ...state, stale: state.path !== path, reload }
}

/** Listens for sales as they happen. `onSale` runs at most every 3 seconds. */
export function useLive(onSale) {
  const [status, setStatus] = useState('connecting')
  const [sales, setSales] = useState([])
  const callback = useRef(onSale)
  useEffect(() => { callback.current = onSale })

  useEffect(() => {
    let socket, retry, pending, closed = false
    const refresh = () => {
      pending ??= setTimeout(() => { pending = null; callback.current() }, 3000)
    }
    const connect = () => {
      socket = new WebSocket(socketUrl())
      socket.onopen = () => setStatus('live')
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data)
        if (message.type === 'SALE') setSales((s) => [message, ...s].slice(0, 12))
        refresh()
      }
      socket.onclose = () => {
        if (closed) return
        setStatus('reconnecting')
        retry = setTimeout(connect, 5000)
      }
    }
    connect()
    // Also refresh on a timer, in case the live connection is down.
    const timer = setInterval(() => callback.current(), 60000)
    return () => {
      closed = true
      clearTimeout(retry); clearTimeout(pending); clearInterval(timer)
      socket.close()
    }
  }, [])
  return { status, sales }
}
