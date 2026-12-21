import { memo } from 'react'
import { dayTime } from '../lib/format'
import { LEVEL_COLOR, LEVEL_LABEL } from '../lib/levels'
import type { Checkpoint, Route } from '../lib/types'

interface Props {
  route: Route
  onFocus: (checkpoint: Checkpoint) => void
}

export const CheckpointTable = memo(function CheckpointTable({ route, onFocus }: Props) {
  return (
    <section className="checkpoints">
      <h2>Checkpoints {route.name}</h2>
      <p className="note">Choose a mile to see it on the map.</p>
      <table>
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">ETA</th>
            <th scope="col">Wind</th>
            <th scope="col">Rain</th>
            <th scope="col">Snow</th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((c) => (
            <tr key={c.mile}>
              <td>
                <button type="button" onClick={() => onFocus(c)} title="Show on the map">
                  {Math.round(c.mile)}
                </button>
              </td>
              <td>{dayTime(c.eta, c.timezone)}</td>
              <td>{c.wind_mph.toFixed(1)}</td>
              <td>{c.rain_in_hr.toFixed(2)}</td>
              <td>{c.snow_in_hr.toFixed(2)}</td>
              <td>
                <span className="level">
                  <i style={{ background: LEVEL_COLOR[c.level] }} />
                  {LEVEL_LABEL[c.level]}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">Wind in mph. Rain and snow in inches per hour.</p>
    </section>
  )
})
