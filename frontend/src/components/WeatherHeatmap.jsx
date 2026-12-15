import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import { HeatLayer } from 'leaflet.heat'

// Intensity = risk level / 4, so the gradient stops line up with the risk colours.
// Low (0) has zero intensity and is left transparent.
const GRADIENT = {
  0.2: '#eab308', // Moderate (0.25)
  0.45: '#f97316', // High (0.5)
  0.7: '#dc2626', // Severe (0.75)
  0.95: '#7e22ce', // No Travel (1.0)
}

// Each forecast point is drawn as four dots inside its own grid cell. This looks smoother
// than one large dot and needs no extra forecasts.
const QUARTERS = [[-0.25, -0.25], [-0.25, 0.25], [0.25, -0.25], [0.25, 0.25]]

function cellPixels(map, heatmap) {
  const { lat_step: dLat, lon_step: dLon } = heatmap.grid
  const c = map.getCenter()
  const a = map.latLngToContainerPoint([c.lat, c.lng])
  const b = map.latLngToContainerPoint([c.lat + dLat, c.lng + dLon])
  return Math.max(4, Math.min(Math.abs(b.x - a.x), Math.abs(b.y - a.y)))
}

export default function WeatherHeatmap({ heatmap, hourIndex }) {
  const map = useMap()
  const layerRef = useRef(null)

  useEffect(() => {
    const layer = new HeatLayer([], { max: 1, minOpacity: 0, maxZoom: 0, gradient: GRADIENT })
    layer.addTo(map)
    layerRef.current = layer
    return () => {
      map.removeLayer(layer)
      layerRef.current = null
    }
  }, [map])

  // Size each dot to the dot spacing (half a grid cell) so the grid reads as a continuous field
  // without neighbouring points stacking into a higher colour.
  useEffect(() => {
    const resize = () => {
      const px = cellPixels(map, heatmap) / 2
      layerRef.current?.setOptions({ radius: px * 0.55, blur: px * 0.45 })
    }
    resize()
    map.on('zoomend', resize)
    return () => map.off('zoomend', resize)
  }, [map, heatmap])

  useEffect(() => {
    const { lat_step: dLat, lon_step: dLon } = heatmap.grid
    const pts = []
    for (const p of heatmap.points) {
      const level = p.levels[hourIndex]
      if (level) for (const [y, x] of QUARTERS) pts.push([p.lat + y * dLat, p.lon + x * dLon, level / 4])
    }
    layerRef.current?.setLatLngs(pts)
  }, [heatmap, hourIndex])

  return null
}
