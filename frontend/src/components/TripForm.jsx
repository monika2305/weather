import { useState } from 'react'

function toLocalInput(date) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

// The next full hour, so a new user never starts with a past time.
function defaultDeparture() {
  const d = new Date(Date.now() + 60 * 60 * 1000)
  d.setMinutes(0, 0, 0)
  return toLocalInput(d)
}

export default function TripForm({ onSubmit, loading, fieldErrors }) {
  const [origin, setOrigin] = useState('Chicago, IL')
  const [destination, setDestination] = useState('Denver, CO')
  const [departure, setDeparture] = useState(defaultDeparture)
  const [loadLb, setLoadLb] = useState(40000)
  const [intervalMiles, setIntervalMiles] = useState(10)
  const [isPast, setIsPast] = useState(false)

  const submit = (e) => {
    e.preventDefault()
    const past = new Date(departure) < new Date()
    setIsPast(past)
    if (past) return // don't send a request that can't succeed
    onSubmit({
      origin,
      destination,
      // datetime-local is the browser's local time; send it as an absolute UTC instant.
      departure: new Date(departure).toISOString(),
      load_lb: Number(loadLb),
      interval_miles: Number(intervalMiles),
    })
  }

  const err = (name) =>
    fieldErrors?.[name] ? <span className="field-error">{fieldErrors[name].join(' ')}</span> : null

  return (
    <form className="trip-form" onSubmit={submit}>
      <label>
        Origin
        <input value={origin} onChange={(e) => setOrigin(e.target.value)} required placeholder="City, address or lat, lon" />
        {err('origin')}
      </label>
      <label>
        Destination
        <input value={destination} onChange={(e) => setDestination(e.target.value)} required placeholder="City, address or lat, lon" />
        {err('destination')}
      </label>
      <label>
        Departure <span className="hint">(your local time)</span>
        <input
          type="datetime-local"
          value={departure}
          onChange={(e) => {
            setDeparture(e.target.value)
            setIsPast(false)
          }}
          required
        />
        {isPast ? (
          <span role="alert" className="field-error">This departure time has already passed. Choose a later time.</span>
        ) : (
          err('departure')
        )}
      </label>
      <div className="row">
        <label>
          Load (lb)
          <input type="number" min="0" max="200000" step="100" value={loadLb} onChange={(e) => setLoadLb(e.target.value)} required />
          {err('load_lb')}
        </label>
        <label>
          Checkpoint every
          <select value={intervalMiles} onChange={(e) => setIntervalMiles(e.target.value)}>
            <option value={10}>10 miles</option>
            <option value={25}>25 miles</option>
            <option value={50}>50 miles</option>
          </select>
          {err('interval_miles')}
        </label>
      </div>
      <button type="submit" disabled={loading}>
        {loading ? 'Planning routes…' : 'Plan routes'}
      </button>
    </form>
  )
}
