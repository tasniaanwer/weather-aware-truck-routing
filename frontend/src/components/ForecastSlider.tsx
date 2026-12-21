import { type CSSProperties, useEffect, useState } from 'react'
import { dayTime } from '../lib/format'
import { LAYER_LABEL, LEVEL_COLOR, LEVEL_LABEL, LEVELS } from '../lib/levels'
import type { LayerName, Plan } from '../lib/types'

const HOURS_PER_SECOND = 5

interface Props {
  plan: Plan
  hour: number
  layer: LayerName
  status: 'loading' | 'ready' | 'failed'
  onHour: (update: (hour: number) => number) => void
  onLayer: (layer: LayerName) => void
  onRetry: () => void
}

export function ForecastSlider({ plan, hour, layer, status, onHour, onLayer, onRetry }: Props) {
  // The plan being played, so a new trip never starts playing by itself.
  const [playing, setPlaying] = useState<Plan | null>(null)
  const running = playing === plan && status === 'ready' && hour < 48

  useEffect(() => {
    if (!running) return
    let last = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const step = ((now - last) / 1000) * HOURS_PER_SECOND
      last = now
      onHour((current) => Math.min(48, current + step))
      frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [running, onHour])

  const label = dayTime(plan.departure + hour * 3600, plan.origin_timezone)
  return (
    <section className="forecast glass" data-covers="bottom" aria-label="Weather forecast">
      <div className="forecast-top">
        <fieldset className="segmented">
          <legend className="sr-only">Heatmap layer</legend>
          {(Object.keys(LAYER_LABEL) as LayerName[]).map((name) => (
            <label key={name}>
              <input
                type="radio"
                name="layer"
                checked={layer === name}
                onChange={() => onLayer(name)}
              />
              <span>{LAYER_LABEL[name]}</span>
            </label>
          ))}
        </fieldset>
        <ul className="legend">
          {LEVELS.map((level) => (
            <li key={level}>
              <i style={{ background: LEVEL_COLOR[level] }} />
              {LEVEL_LABEL[level]}
            </li>
          ))}
        </ul>
      </div>
      <div className="forecast-row">
        <button
          type="button"
          className="play"
          disabled={status !== 'ready'}
          aria-label={running ? 'Pause forecast' : 'Play forecast'}
          onClick={() => {
            if (!running && hour >= 48) onHour(() => 0)
            setPlaying(running ? null : plan)
          }}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d={running ? 'M3 2h4v12H3zM9 2h4v12H9z' : 'M4 2l10 6-10 6z'} />
          </svg>
        </button>
        <div className="track">
          <input
            type="range"
            min={0}
            max={48}
            step={0.25}
            value={hour}
            style={{ '--played': `${(hour / 48) * 100}%` } as CSSProperties}
            aria-label="Hours after departure"
            aria-valuetext={`${label}, ${Math.round(hour)} hours after departure`}
            onChange={(event) => {
              const value = Number(event.target.value)
              setPlaying(null)
              onHour(() => value)
            }}
          />
          <div className="ticks" aria-hidden="true">
            {[0, 12, 24, 36, 48].map((tick) => (
              <span key={tick}>{tick === 0 ? 'Departure' : `+${tick} h`}</span>
            ))}
          </div>
        </div>
        <output>
          {label}
          {status === 'ready' && <small>{Math.round(hour)} h after departure</small>}
          {status === 'loading' && <small>Loading heatmap…</small>}
          {status === 'failed' && (
            <button type="button" className="link" onClick={onRetry}>
              Heatmap failed. Retry
            </button>
          )}
        </output>
      </div>
    </section>
  )
}
