// Mirrors backend/routing/risk.py levels: 0 Low … 4 No Travel.
export const LEVELS = [
  { value: 0, label: 'Low', color: '#16a34a' },
  { value: 1, label: 'Moderate', color: '#eab308' },
  { value: 2, label: 'High', color: '#f97316' },
  { value: 3, label: 'Severe', color: '#dc2626' },
  { value: 4, label: 'No Travel', color: '#7e22ce' },
]

export const levelColor = (value) => LEVELS[value]?.color ?? '#9ca3af'

export const ROUTE_COLORS = ['#2563eb', '#0d9488', '#be185d']

export function formatDuration(seconds) {
  const m = Math.round(seconds / 60)
  const h = Math.floor(m / 60)
  return h ? `${h} h ${String(m % 60).padStart(2, '0')} min` : `${m} min`
}

export function formatTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  })
}

export const fmt = (n, digits = 1) => (n == null ? '–' : Number(n).toFixed(digits))
