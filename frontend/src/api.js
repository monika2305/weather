// Set VITE_API_BASE to call a backend on another origin; by default the Vite proxy is used.
const BASE = import.meta.env.VITE_API_BASE || ''

async function request(path, options) {
  let resp
  try {
    resp = await fetch(`${BASE}${path}`, options)
  } catch {
    throw new Error('Could not reach the backend. Is Django running on port 8000?')
  }
  const data = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    const fallback =
      resp.status === 502 || resp.status === 504
        ? 'Could not reach the backend. Is Django running on port 8000?'
        : `Request failed (${resp.status})`
    const err = new Error(data.error || fallback)
    err.fields = data.fields
    throw err
  }
  return data
}

export const planTrip = (body) =>
  request('/api/routes/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const fetchHeatmap = (params) => request(`/api/heatmap/?${new URLSearchParams(params)}`)
