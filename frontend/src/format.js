const rupees = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const whole = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })

export const money = (v) => (v == null ? '–' : rupees.format(v))
export const number = (v) => (v == null ? '–' : whole.format(v))
export const percent = (v) => (v == null ? '–' : `${v.toFixed(1)}%`)

/** ₹2.4L and ₹1.2Cr, as sums are written in India. */
export function shortMoney(v) {
  const size = Math.abs(v)
  if (size >= 1e7) return `₹${+(v / 1e7).toFixed(2)}Cr`
  if (size >= 1e5) return `₹${+(v / 1e5).toFixed(1)}L`
  if (size >= 1e3) return `₹${+(v / 1e3).toFixed(1)}K`
  return `₹${Math.round(v)}`
}

// Dates from the API without a zone are already shop time, so format them as they are.
const parse = (iso) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
export const shortDate = (iso) => parse(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
export const fullDate = (iso) =>
  parse(iso).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
export const shopToday = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
export const hourOf = (iso) => `${iso.slice(11, 13)}:00`
export const shopTime = (iso) => new Date(iso).toLocaleTimeString('en-IN', {
  hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata',
})
export const shopDate = (iso) => new Date(iso).toLocaleDateString('en-IN', {
  day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata',
})

export function formatMetric(metric, value) {
  if (['revenue', 'profit', 'aov'].includes(metric)) return money(value)
  if (['margin', 'confidence'].includes(metric)) return percent(value)
  return number(value)
}
