import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { useLive } from './api'
import { Choice } from './components/ui'
import { shopToday } from './format'

const PAGES = {
  overview: ['Overview', lazy(() => import('./pages/Overview'))],
  products: ['Products', lazy(() => import('./pages/Products'))],
  stock: ['Stock', lazy(() => import('./pages/Stock'))],
  forecast: ['Forecast', lazy(() => import('./pages/Forecast'))],
  insights: ['Insights', lazy(() => import('./pages/Insights'))],
  ask: ['Ask', lazy(() => import('./pages/Ask'))],
}
const CATEGORIES = ['Beverages', 'Snacks', 'Dairy', 'Personal Care', 'Home Care']
const RANGES = [['today', 'Today'], ['7d', '7 days'], ['30d', '30 days'], ['90d', '90 days'], ['custom', 'Custom']]
const STATUS = { live: 'Live', connecting: 'Connecting', reconnecting: 'Reconnecting' }

const pageFromUrl = () => (location.hash.slice(1) in PAGES ? location.hash.slice(1) : 'overview')

function useTheme() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch { /* private browsing */ }
    setTheme(next)
  }
  return [theme, toggle]
}

export default function App() {
  const [page, setPage] = useState(pageFromUrl)
  const [range, setRange] = useState('7d')
  const [dates, setDates] = useState({ start: '', end: '' })
  const [category, setCategory] = useState('')
  const [tick, setTick] = useState(0)
  const [theme, toggleTheme] = useTheme()
  const { status, sales } = useLive(useCallback(() => setTick((n) => n + 1), []))

  useEffect(() => {
    const onHash = () => setPage(pageFromUrl())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const [title, Page] = PAGES[page]
  useEffect(() => { document.title = `${title} | FMCG Pulse` }, [title])
  const custom = range === 'custom' && dates.start && dates.end && dates.start <= dates.end
  const query = new URLSearchParams({
    ...(custom ? dates : { range: range === 'custom' ? '7d' : range }), ...(category && { category }),
  }).toString()

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <img src="/favicon.svg" alt="" width="32" height="32" />
          <div><h1>FMCG Pulse</h1><p>A simulated corner shop, trading live</p></div>
        </div>
        <span className={`status ${status}`} role="status">{STATUS[status]}</span>
        <button className="button" onClick={toggleTheme}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</button>
      </header>
      <nav aria-label="Pages">
        {Object.entries(PAGES).map(([key, [name]]) => (
          <a key={key} href={`#${key}`} aria-current={page === key ? 'page' : undefined}>{name}</a>
        ))}
      </nav>
      {page !== 'ask' && (
        <div className="filters">
          {['overview', 'products'].includes(page) && <Choice label="Period" options={RANGES} value={range} onChange={setRange} />}
          {['overview', 'products'].includes(page) && range === 'custom' && (
            <div className="dates">
              <label>From <input type="date" max={dates.end || shopToday()} value={dates.start} onChange={(e) => setDates({ ...dates, start: e.target.value })} /></label>
              <label>To <input type="date" min={dates.start} max={shopToday()} value={dates.end} onChange={(e) => setDates({ ...dates, end: e.target.value })} /></label>
              {!custom && <span>Showing 7 days until both dates are set</span>}
            </div>
          )}
          <label>Category{' '}
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All</option>
              {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
        </div>
      )}
      <main>
        <Suspense fallback={<div className="skeleton"><span /><span /><span /></div>}>
          <Page query={query} range={range} category={category} setCategory={setCategory} live={sales} tick={tick} />
        </Suspense>
      </main>
      <footer>All sales and products are simulated. Times are Indian Standard Time.</footer>
    </div>
  )
}
