import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { CheckpointTable } from './components/CheckpointTable'
import { ForecastSlider } from './components/ForecastSlider'
import { MapBoundary } from './components/MapBoundary'
import { RouteCard } from './components/RouteCard'
import { TripForm } from './components/TripForm'
import { fetchHeatmap, fetchPlan } from './lib/api'
import { dateTime } from './lib/format'
import type { Checkpoint, Heatmap, LayerName, Plan, PlanRequest } from './lib/types'
import { distance, saveUnits, startingUnits, type Units, UnitsContext, weight } from './lib/units'

const MapView = lazy(() => import('./components/MapView'))

function reason({ reason, distances }: Plan['recommendation'], units: Units) {
  if (!distances || units === 'us') return reason
  const { level, best_mi, next_mi } = distances
  return `Least ${level} distance: ${distance(best_mi, units)} against ${distance(next_mi, units)} on the next best route.`
}

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [trip, setTrip] = useState<PlanRequest | null>(null) // the trip the plan answers
  const [editing, setEditing] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focus, setFocus] = useState<Checkpoint | null>(null)
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null)
  const [heatFailed, setHeatFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [layer, setLayer] = useState<LayerName>('risk')
  const [hour, setHour] = useState(0)
  const [units, setUnits] = useState<Units>(startingUnits)
  const comparing = useRef(false)
  const heading = useRef<HTMLHeadingElement>(null)

  /** `prepare` looks up the places, so one busy state covers the whole wait. */
  async function compare(prepare: () => Promise<PlanRequest>) {
    if (comparing.current) return
    comparing.current = true
    setBusy(true)
    setError(null)
    try {
      const wanted = await prepare()
      const next = await fetchPlan(wanted)
      setPlan(next)
      setTrip(wanted)
      setSelectedId(next.recommendation.route_id ?? next.routes[0].id)
      setHeatmap(null)
      setHeatFailed(false)
      setFocus(null)
      setHour(0)
      setEditing(false)
    } catch (problem) {
      setError((problem as Error).message)
    }
    comparing.current = false
    setBusy(false)
  }

  // The heatmap loads after the routes, so the answer is on screen first.
  useEffect(() => {
    if (!plan) return
    const control = new AbortController()
    fetchHeatmap(plan, control.signal)
      .then(setHeatmap)
      .catch(() => {
        if (!control.signal.aborted) setHeatFailed(true)
      })
    return () => control.abort()
  }, [plan, attempt])

  // The form has just closed, so keyboard and screen reader users continue at the answer.
  useEffect(() => {
    if (!plan) return
    heading.current?.focus({ preventScroll: true })
    heading.current?.closest('.panel')?.scrollTo({ top: 0 })
    window.scrollTo({ top: 0 })
  }, [plan])

  const select = useCallback((id: string) => {
    setSelectedId(id)
    setFocus(null)
  }, [])
  // A copy, so choosing the same checkpoint again still moves the map.
  const focusOn = useCallback((checkpoint: Checkpoint) => setFocus({ ...checkpoint }), [])

  const selected = plan?.routes.find((route) => route.id === selectedId)
  const time = plan ? plan.departure + hour * 3600 : 0
  const showResults = plan && trip && !busy

  function chooseUnits(next: Units) {
    setUnits(next)
    saveUnits(next)
  }

  return (
    <UnitsContext value={units}>
      <div className={`app${plan ? ' has-plan' : ''}`}>
        <main className="stage">
          <MapBoundary>
            <Suspense fallback={<div className="map" />}>
              <MapView
                plan={plan}
                selectedId={selectedId}
                heatmap={heatmap}
                layer={layer}
                hour={hour}
                focus={focus}
                onSelect={select}
              />
            </Suspense>
          </MapBoundary>
          {plan && (
            <ForecastSlider
              plan={plan}
              hour={hour}
              layer={layer}
              status={heatmap ? 'ready' : heatFailed ? 'failed' : 'loading'}
              onHour={setHour}
              onLayer={setLayer}
              onRetry={() => {
                setHeatFailed(false)
                setAttempt((n) => n + 1)
              }}
            />
          )}
        </main>
        <div className="panel glass" data-covers="left">
          <header>
            <h1>Truck routes by weather</h1>
            <fieldset className="segmented units">
              <legend className="sr-only">Units</legend>
              {(['us', 'metric'] as const).map((value) => (
                <label key={value}>
                  <input
                    type="radio"
                    name="units"
                    checked={units === value}
                    onChange={() => chooseUnits(value)}
                  />
                  <span>{value === 'us' ? 'mi · lb' : 'km · kg'}</span>
                </label>
              ))}
            </fieldset>
            {!plan && (
              <p>
                Compare routes by the weather you will meet when you get there, anywhere you can
                drive.
              </p>
            )}
          </header>

          {showResults && (
            <div className="trip">
              <div>
                <h2 ref={heading} tabIndex={-1}>
                  {trip.origin.label} to {trip.destination.label}
                </h2>
                <p className="note">
                  Leaves {dateTime(plan.departure, plan.origin_timezone)} with{' '}
                  {weight(plan.load_lb, units)}. Weather checked every{' '}
                  {distance(plan.interval_mi, units)}.
                </p>
              </div>
              <button
                type="button"
                className="quiet"
                aria-expanded={editing}
                aria-controls="trip-form"
                onClick={() => setEditing(!editing)}
              >
                {editing ? 'Close' : 'Edit trip'}
              </button>
            </div>
          )}

          {/* Hidden rather than removed, so it keeps what was typed. */}
          <div id="trip-form" hidden={!editing && !busy}>
            <TripForm busy={busy} onSubmit={compare} />
          </div>

          {error && (
            <p className="alert" role="alert">
              {error}
            </p>
          )}
          {busy && (
            <div className="waiting" role="status">
              <p className="note">
                Finding routes and forecasts. Long trips take up to 30 seconds.
              </p>
              <div className="skeleton" />
              <div className="skeleton" />
              <div className="skeleton" />
            </div>
          )}
          {showResults && (
            <div className="results">
              <p className={plan.recommendation.route_id ? 'reason' : 'alert'} role="status">
                {reason(plan.recommendation, units)}
              </p>
              {plan.notice && <p className="note">{plan.notice}</p>}
              {plan.routes.map((route) => (
                <RouteCard
                  key={route.id}
                  route={route}
                  recommended={route.id === plan.recommendation.route_id}
                  selected={route.id === selectedId}
                  time={time}
                  onSelect={select}
                />
              ))}
              <p className="note">Times are driving time only, without rest stops.</p>
            </div>
          )}
          {showResults && selected && <CheckpointTable route={selected} onFocus={focusOn} />}
        </div>
      </div>
    </UnitsContext>
  )
}
