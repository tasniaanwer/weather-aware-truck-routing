import { memo } from 'react'
import { dayTime } from '../lib/format'
import { LEVEL_COLOR, LEVEL_LABEL } from '../lib/levels'
import type { Checkpoint, Route } from '../lib/types'
import { rain, snow, speed, toDistance, useUnits } from '../lib/units'

interface Props {
  route: Route
  onFocus: (checkpoint: Checkpoint) => void
}

export const CheckpointTable = memo(function CheckpointTable({ route, onFocus }: Props) {
  const units = useUnits()
  const mark = units === 'us' ? 'Mile' : 'Km'
  return (
    <section className="checkpoints">
      <h2>Checkpoints {route.name}</h2>
      <p className="note">Choose a {mark.toLowerCase()} mark to see it on the map.</p>
      <table>
        <thead>
          <tr>
            <th scope="col">{mark}</th>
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
                  {Math.round(toDistance(c.mile, units))}
                </button>
              </td>
              <td>{dayTime(c.eta, c.timezone)}</td>
              <td>{speed(c.wind_mph, units)}</td>
              <td>{rain(c.rain_in_hr, units)}</td>
              <td>{snow(c.snow_in_hr, units)}</td>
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
      <p className="note">
        {units === 'us'
          ? 'Wind in mph. Rain and snow in inches per hour.'
          : 'Wind in km/h. Rain in millimetres and snow in centimetres per hour.'}
      </p>
    </section>
  )
})
