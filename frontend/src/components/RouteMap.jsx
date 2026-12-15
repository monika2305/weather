import { useEffect, useRef } from 'react'
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import { ROUTE_COLORS, fmt, formatTime, levelColor } from '../risk'
import { Level } from './CheckpointTable'
import WeatherHeatmap from './WeatherHeatmap'

const endpointIcon = (text) =>
  L.divIcon({ className: 'endpoint-icon', html: `<span>${text}</span>`, iconSize: [24, 24] })

function FitBounds({ bbox }) {
  const map = useMap()
  useEffect(() => {
    if (bbox) map.fitBounds([[bbox.south, bbox.west], [bbox.north, bbox.east]], { padding: [30, 30] })
  }, [map, bbox])
  return null
}

function FocusCheckpoint({ focus, markerRefs }) {
  const map = useMap()
  useEffect(() => {
    if (!focus) return
    map.flyTo([focus.cp.lat, focus.cp.lon], Math.max(map.getZoom(), 8), { duration: 0.6 })
    const marker = markerRefs.current[focus.key]
    if (marker) setTimeout(() => marker.openPopup(), 650)
  }, [map, focus, markerRefs])
  return null
}

function CheckpointPopup({ route, cp }) {
  return (
    <div className="cp-popup">
      <strong>{route.label} · mile {fmt(cp.mile, 0)}</strong>
      <div>ETA {formatTime(cp.eta)}</div>
      <div className="hint">Forecast hour {formatTime(cp.forecast_hour)}</div>
      <table>
        <tbody>
          <tr>
            <th>Wind</th>
            <td>{fmt(cp.wind_mph)} mph <span className="hint">(gusts {fmt(cp.gust_mph)})</span></td>
            <td><Level level={cp.wind_level} /></td>
          </tr>
          <tr><th>Rain</th><td>{fmt(cp.rain_in_hr, 2)} in/h</td><td><Level level={cp.rain_level} /></td></tr>
          <tr><th>Snow</th><td>{fmt(cp.snow_in_hr, 2)} in/h</td><td><Level level={cp.snow_level} /></td></tr>
          <tr><th>Overall</th><td /><td><Level level={cp.level} /></td></tr>
        </tbody>
      </table>
      {cp.overrides.map((o) => (
        <div key={o} className="override">Load rule: {o} (wind was {cp.wind_threshold_level.label} by threshold)</div>
      ))}
      <div className="hint">Covers the {fmt(cp.segment_miles)} mi before this point</div>
    </div>
  )
}

export default function RouteMap({ result, selected, focus, heatmap, showHeatmap, hourIndex }) {
  const markerRefs = useRef({})
  // Draw the selected route last so it sits on top.
  const ordered = result ? [...result.routes].sort((a, b) => (a.index === selected) - (b.index === selected)) : []

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} className="map" preferCanvas>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {heatmap && showHeatmap && <WeatherHeatmap heatmap={heatmap} hourIndex={hourIndex} />}
      {result && <FitBounds bbox={result.bbox} />}
      <FocusCheckpoint focus={focus} markerRefs={markerRefs} />

      {ordered.map((r) => {
        const active = r.index === selected
        return (
          <Polyline
            key={`line-${r.index}`}
            positions={r.geometry_simplified}
            pathOptions={{
              color: ROUTE_COLORS[r.index],
              weight: active ? 13 : 9, // wider than the markers, so the route colour stays visible
              opacity: active ? 0.9 : 0.5,
              dashArray: r.summary.not_recommended ? '8 6' : null,
            }}
          >
            <Tooltip sticky>
              {r.label}{r.recommended ? ' (recommended)' : ''}{r.summary.not_recommended ? ' (not recommended)' : ''}
            </Tooltip>
          </Polyline>
        )
      })}

      {ordered.map((r) =>
        r.checkpoints.map((cp) => {
          const key = `${r.index}-${cp.mile}`
          const active = r.index === selected
          return (
            <CircleMarker
              key={key}
              ref={(m) => { markerRefs.current[key] = m }}
              center={[cp.lat, cp.lon]}
              radius={active ? 4 : 3}
              pathOptions={{
                // Markers show risk only; the route colour is on the line.
                color: '#fff',
                weight: 1,
                fillColor: levelColor(cp.level.value),
                fillOpacity: 1,
              }}
            >
              <Popup><CheckpointPopup route={r} cp={cp} /></Popup>
            </CircleMarker>
          )
        }),
      )}

      {result && (
        <>
          <Marker position={[result.origin.lat, result.origin.lon]} icon={endpointIcon('O')}>
            <Tooltip>Origin: {result.origin.label}</Tooltip>
          </Marker>
          <Marker position={[result.destination.lat, result.destination.lon]} icon={endpointIcon('D')}>
            <Tooltip>Destination: {result.destination.label}</Tooltip>
          </Marker>
        </>
      )}
    </MapContainer>
  )
}
