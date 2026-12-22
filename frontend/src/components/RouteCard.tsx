import { memo } from 'react'
import { clockTime, dayTime, duration } from '../lib/format'
import { mileAtTime } from '../lib/geo'
import { LEVEL_COLOR, LEVEL_LABEL, LEVELS } from '../lib/levels'
import type { Route } from '../lib/types'
import { distance, KM_PER_MI, UNIT, type Units, useUnits } from '../lib/units'

/** Gusts are not scored, but from here up a driver should hear about them. */
const STRONG_GUST_MPH = 45

interface Props {
  route: Route
  recommended: boolean
  selected: boolean
  time: number
  onSelect: (id: string) => void
}

function riskSummary(route: Route, units: Units) {
  const parts = LEVELS.slice(1)
    .reverse()
    .filter((level) => route.miles_by_level[level] > 0)
    .map((level) => `${distance(route.miles_by_level[level], units)} ${LEVEL_LABEL[level]}`)
  return parts.length ? parts.join(', ') : 'Low risk the whole way'
}

/** The route from start to end, coloured by risk. Fixed while the forecast plays. */
const RiskStrip = memo(function RiskStrip({ route, units }: { route: Route; units: Units }) {
  const total = route.checkpoints[route.checkpoints.length - 1].to_mile
  return route.checkpoints.map((c) => (
    <i
      key={c.mile}
      title={`At ${distance(c.mile, units)}, ${clockTime(c.eta, c.timezone)}: ${LEVEL_LABEL[c.level]}`}
      style={{
        width: `${((c.to_mile - c.from_mile) / (total || 1)) * 100}%`,
        background: LEVEL_COLOR[c.level],
      }}
    />
  ))
})

export function RouteCard({ route, recommended, selected, time, onSelect }: Props) {
  const units = useUnits()
  const end = route.checkpoints[route.checkpoints.length - 1]
  const gustMph = Math.max(...route.checkpoints.map((c) => c.gust_mph))
  const gust = Math.round(units === 'us' ? gustMph : gustMph * KM_PER_MI)
  const position = (mileAtTime(route, time) / (end.mile || 1)) * 100
  return (
    <button
      type="button"
      className="route-card"
      aria-pressed={selected}
      onClick={() => onSelect(route.id)}
    >
      {recommended && <span className="badge">Recommended</span>}
      <span className="route-name">{route.name}</span>
      <span className="route-time">{duration(route.duration_s)}</span>
      <span className="route-meta">
        {distance(route.distance_mi, units)}, arrives {dayTime(end.eta, end.timezone)}
      </span>
      <span className="strip" aria-hidden="true">
        <RiskStrip route={route} units={units} />
        <b style={{ left: `${position}%` }} />
      </span>
      <span className="route-risk">
        <span>{riskSummary(route, units)}</span>
        <span>Average risk {route.average_risk.toFixed(2)} of 4</span>
      </span>
      {gustMph >= STRONG_GUST_MPH && (
        <span className="caution">
          Gusts up to {gust} {UNIT[units].speed}. Gusts are not part of the score.
        </span>
      )}
      {route.truck_restricted && (
        <span className="caution">
          Includes a road mapped as closed to trucks, because no other way was found. Check it
          before you drive.
        </span>
      )}
    </button>
  )
}
