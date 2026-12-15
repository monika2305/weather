import { fmt, formatTime, levelColor } from '../risk'

const Level = ({ level }) => (
  <span className="level" style={{ background: levelColor(level.value) }}>{level.label}</span>
)

export default function CheckpointTable({ route, onFocus }) {
  return (
    <div className="cp-table-wrap">
      <h3>{route.label} checkpoints</h3>
      <table className="cp-table">
        <thead>
          <tr>
            <th>Mile</th><th>ETA</th><th>Wind mph</th><th>Rain in/h</th><th>Snow in/h</th><th>Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((c) => (
            <tr key={c.mile} onClick={() => onFocus(c)} title="Show on map">
              <td>{fmt(c.mile, 0)}</td>
              <td>{formatTime(c.eta)}</td>
              <td>{fmt(c.wind_mph)}</td>
              <td>{fmt(c.rain_in_hr, 2)}</td>
              <td>{fmt(c.snow_in_hr, 2)}</td>
              <td><Level level={c.level} />{c.overrides.length > 0 && <span title={c.overrides.join('\n')}> ⚖</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export { Level }
