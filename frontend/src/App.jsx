import { useRef, useState } from 'react'
import { fetchHeatmap, planTrip } from './api'
import CheckpointTable from './components/CheckpointTable'
import ForecastSlider from './components/ForecastSlider'
import RouteMap from './components/RouteMap'
import RouteSummary from './components/RouteSummary'
import TripForm from './components/TripForm'

export default function App() {
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)
  const [focus, setFocus] = useState(null)

  const [heatmap, setHeatmap] = useState(null)
  const [heatLoading, setHeatLoading] = useState(false)
  const [heatError, setHeatError] = useState(null)
  const [hourIndex, setHourIndex] = useState(0)
  const [showHeatmap, setShowHeatmap] = useState(true)
  const requestId = useRef(0)

  const submit = async (body) => {
    const id = ++requestId.current
    setLoading(true)
    setError(null)
    setHeatmap(null)
    setHeatError(null)
    try {
      const data = await planTrip(body)
      if (id !== requestId.current) return
      setResult(data)
      setSelected(data.recommended_index)
      setFocus(null)
      setHourIndex(0)

      // The heatmap is fetched once for all 48 hours; the slider only redraws.
      setHeatLoading(true)
      fetchHeatmap({ ...data.bbox, departure: data.departure, load_lb: data.load_lb })
        .then((h) => id === requestId.current && setHeatmap(h))
        .catch((e) => id === requestId.current && setHeatError(e.message))
        .finally(() => id === requestId.current && setHeatLoading(false))
    } catch (e) {
      if (id !== requestId.current) return
      setError(e)
      setResult(null) // don't leave the previous trip on screen under an error
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }

  const selectedRoute = result?.routes.find((r) => r.index === selected)
  const recommended = result?.routes.find((r) => r.recommended)

  return (
    <div className="layout">
      <aside className="sidebar">
        <h1>Weather-Aware Truck Routing</h1>
        <TripForm onSubmit={submit} loading={loading} fieldErrors={error?.fields} />
        {error && (
          <div role="alert" className="alert error">
            {error.fields ? 'Please fix the highlighted fields.' : error.message}
          </div>
        )}

        {result && (
          <>
            {result.notices.map((n) => (
              <div key={n} role="alert" className={`alert ${n.includes('No Travel') ? 'error' : 'warn'}`}>{n}</div>
            ))}
            <div className="recommendation">
              Recommended: <strong>{recommended.label}</strong>
              <span className="hint"> · {result.origin.label} → {result.destination.label} · {result.load_lb.toLocaleString()} lb</span>
            </div>
            <RouteSummary routes={result.routes} selected={selected} onSelect={setSelected} />
            {selectedRoute && (
              <CheckpointTable
                route={selectedRoute}
                onFocus={(cp) => setFocus({ cp, key: `${selectedRoute.index}-${cp.mile}` })}
              />
            )}
          </>
        )}
      </aside>

      <main className="map-area">
        <RouteMap
          result={result}
          selected={selected}
          focus={focus}
          heatmap={heatmap}
          showHeatmap={showHeatmap}
          hourIndex={hourIndex}
        />
        {error && !error.fields && <div className="map-message">{error.message}</div>}
        {result && (
          <ForecastSlider
            heatmap={heatmap}
            hourIndex={hourIndex}
            onHour={setHourIndex}
            show={showHeatmap}
            onShow={setShowHeatmap}
            loading={heatLoading}
            error={heatError}
          />
        )}
      </main>
    </div>
  )
}
