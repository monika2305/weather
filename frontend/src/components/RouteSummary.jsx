import { LEVELS, ROUTE_COLORS, fmt, formatDuration, formatTime, levelColor } from '../risk'

const MILE_KEYS = ['low_miles', 'moderate_miles', 'high_miles', 'severe_miles', 'no_travel_miles']

function MileBar({ summary }) {
  const total = MILE_KEYS.reduce((acc, k) => acc + summary[k], 0) || 1
  return (
    <div className="mile-bar" aria-hidden="true">
      {MILE_KEYS.map((k, i) =>
        summary[k] > 0 ? (
          <span key={k} style={{ width: `${(summary[k] / total) * 100}%`, background: LEVELS[i].color }} />
        ) : null,
      )}
    </div>
  )
}

export default function RouteSummary({ routes, selected, onSelect }) {
  return (
    <div className="route-cards">
      {routes.map((r) => {
        const s = r.summary
        return (
          <button
            type="button"
            key={r.index}
            className={`route-card${selected === r.index ? ' selected' : ''}`}
            style={{ borderLeftColor: ROUTE_COLORS[r.index] }}
            onClick={() => onSelect(r.index)}
          >
            <div className="route-card-head">
              <strong>{r.label}</strong>
              <span className="rank">#{r.rank}</span>
              {r.recommended && <span className="badge good">Recommended</span>}
              {s.not_recommended && <span className="badge bad">Not recommended</span>}
            </div>
            <div className="route-meta">
              {fmt(r.length_miles)} mi · {formatDuration(r.travel_seconds)} · avg {fmt(r.avg_speed_mph, 0)} mph
              <br />
              Arrive {formatTime(r.arrival)}
            </div>
            <MileBar summary={s} />
            <table className="mini">
              <tbody>
                <tr>
                  <th style={{ color: levelColor(4) }}>No Travel</th><td>{fmt(s.no_travel_miles)} mi</td>
                  <th style={{ color: levelColor(3) }}>Severe</th><td>{fmt(s.severe_miles)} mi</td>
                </tr>
                <tr>
                  <th style={{ color: levelColor(2) }}>High</th><td>{fmt(s.high_miles)} mi</td>
                  <th>Avg risk</th><td>{fmt(s.avg_risk, 2)} / 4</td>
                </tr>
              </tbody>
            </table>
            <div className="hint">Checkpoints every {s.interval_miles} mi · {r.checkpoints.length} checkpoints</div>
          </button>
        )
      })}
    </div>
  )
}
