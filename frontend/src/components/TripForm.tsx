import { useState } from 'react'
import { searchPlaces } from '../lib/api'
import type { Place, PlanRequest } from '../lib/types'
import {
  fromWeight,
  KG_PER_LB,
  toDistance,
  toWeight,
  UNIT,
  type Units,
  useUnits,
} from '../lib/units'
import { PlaceInput } from './PlaceInput'

interface Props {
  busy: boolean
  onSubmit: (prepare: () => Promise<PlanRequest>) => void
}

type Draft = { text: string; place: Place | null }

const MAX_LOAD_LB = 60_000

const picked = (place: Place): Draft => ({ text: place.label, place })

function tomorrowMorning() {
  const date = new Date()
  date.setDate(date.getDate() + 1)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T08:00`
}

/** Use the chosen suggestion, or the best match for text typed without choosing one. */
async function resolve({ text, place }: Draft) {
  if (place) return place
  const typed = text.trim()
  if (!typed) throw new Error('Enter both an origin and a destination.')
  if (typed.length < 3) throw new Error(`“${typed}” is too short. Type the full city name.`)
  const [best] = await searchPlaces(typed)
  if (!best)
    throw new Error(`No place found for “${typed}”. Check the spelling or add the country.`)
  return best
}

export function TripForm({ busy, onSubmit }: Props) {
  const [origin, setOrigin] = useState(
    picked({ label: 'Chicago, Illinois, United States', lat: 41.87556, lon: -87.62442 }),
  )
  const [destination, setDestination] = useState(
    picked({ label: 'Denver, Colorado, United States', lat: 39.73924, lon: -104.98486 }),
  )
  const [departure, setDeparture] = useState(tomorrowMorning)
  const units = useUnits()
  // The load as typed, in the units it was typed in, so switching units never loses it.
  const [load, setLoad] = useState({ text: '42000', units: 'us' as Units })
  const loadText =
    load.units === units || load.text === ''
      ? load.text
      : String(toWeight(fromWeight(Number(load.text), load.units), units))
  const [interval, setInterval] = useState(25)

  async function prepare(): Promise<PlanRequest> {
    const [from, to] = await Promise.all([resolve(origin), resolve(destination)])
    // Show which place was used, unless the driver has typed something else meanwhile.
    setOrigin((now) => (now === origin ? picked(from) : now))
    setDestination((now) => (now === destination ? picked(to) : now))
    return {
      origin: from,
      destination: to,
      departure_local: departure,
      load_lb: fromWeight(Number(load.text), load.units),
      interval_mi: interval,
    }
  }

  function swap() {
    setOrigin(destination)
    setDestination(origin)
  }

  return (
    <form
      className="trip-form"
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit(prepare)
      }}
    >
      <div className="places">
        <PlaceInput
          label="Origin"
          text={origin.text}
          onType={(text) => setOrigin({ text, place: null })}
          onPick={(place) => setOrigin(picked(place))}
        />
        <PlaceInput
          label="Destination"
          text={destination.text}
          onType={(text) => setDestination({ text, place: null })}
          onPick={(place) => setDestination(picked(place))}
        />
        <button
          type="button"
          className="swap"
          aria-label="Swap origin and destination"
          onClick={swap}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M5 14V3M2 6l3-3 3 3M11 2v11M8 10l3 3 3-3" />
          </svg>
        </button>
      </div>
      <div className="pair">
        <div className="field">
          <label htmlFor="departure">Departure, origin time</label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={departure}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load, {UNIT[units].weight}</label>
          <input
            id="load"
            type="number"
            required
            min={0}
            max={units === 'us' ? MAX_LOAD_LB : Math.floor(MAX_LOAD_LB * KG_PER_LB)}
            step={1}
            inputMode="numeric"
            value={loadText}
            onChange={(event) => setLoad({ text: event.target.value, units })}
          />
        </div>
      </div>
      <fieldset className="segmented">
        <legend>Check the weather every</legend>
        {[10, 25, 50].map((value) => (
          <label key={value}>
            <input
              type="radio"
              name="interval"
              checked={interval === value}
              onChange={() => setInterval(value)}
            />
            <span>
              {Math.round(toDistance(value, units))} {UNIT[units].distance}
            </span>
          </label>
        ))}
      </fieldset>
      <button className="primary" disabled={busy}>
        {busy ? 'Comparing routes…' : 'Compare routes'}
      </button>
    </form>
  )
}
