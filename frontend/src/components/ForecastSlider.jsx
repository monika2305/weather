import { LEVELS, formatTime } from '../risk'

export default function ForecastSlider({ heatmap, hourIndex, onHour, show, onShow, loading, error }) {
  return (
    <div className="forecast-panel">
      <div className="forecast-head">
        <label className="inline">
          <input type="checkbox" checked={show} onChange={(e) => onShow(e.target.checked)} /> Weather heatmap
        </label>
        <span className="hint">Overall risk</span>
      </div>
      {loading && <div className="hint">Loading 48-hour corridor forecast…</div>}
      {error && <div className="field-error">Heatmap unavailable: {error}</div>}
      {heatmap && (
        <>
          <input
            type="range"
            min={0}
            max={heatmap.hours.length - 1}
            value={hourIndex}
            onChange={(e) => onHour(Number(e.target.value))}
            aria-label="Forecast hour after departure"
          />
          <div className="forecast-label">
            <strong>+{hourIndex} h</strong> from departure · {formatTime(heatmap.hours[hourIndex])}
            {heatmap.hours.length < 49 && <span className="hint"> (forecast ends at +{heatmap.hours.length - 1} h)</span>}
          </div>
        </>
      )}
      <div className="legend">
        {LEVELS.map((l) => (
          <span key={l.value}><i style={{ background: l.color }} />{l.label}</span>
        ))}
      </div>
    </div>
  )
}
