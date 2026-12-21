import { useEffect, useId, useState } from 'react'
import { searchPlaces } from '../lib/api'
import type { Place } from '../lib/types'

interface Props {
  label: string
  text: string
  onType: (text: string) => void
  onPick: (place: Place) => void
}

export function PlaceInput({ label, text, onType, onPick }: Props) {
  const id = useId()
  const [places, setPlaces] = useState<Place[]>([])
  const [active, setActive] = useState(-1)
  const [query, setQuery] = useState('') // set by typing only, so a pick does not search again

  useEffect(() => {
    if (query.trim().length < 3) return
    const control = new AbortController()
    const timer = setTimeout(() => {
      searchPlaces(query, control.signal)
        .then((found) => {
          setPlaces(found)
          setActive(-1)
        })
        .catch(() => {}) // submitting the form searches again and reports failures
    }, 250)
    return () => {
      clearTimeout(timer)
      control.abort()
    }
  }, [query])

  // Once the text is no longer what was typed, the suggestions are out of date.
  const open = places.length > 0 && query === text

  const close = () => {
    setPlaces([])
    setQuery('')
  }
  const pick = (place: Place) => {
    onPick(place)
    close()
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        required
        autoComplete="off"
        placeholder="City or address"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined}
        onChange={(event) => {
          onType(event.target.value)
          setQuery(event.target.value)
          if (event.target.value.trim().length < 3) setPlaces([])
        }}
        onBlur={close}
        onKeyDown={(event) => {
          if (!open) return
          if (event.key === 'ArrowDown') setActive((active + 1) % places.length)
          else if (event.key === 'ArrowUp') setActive((active - 1 + places.length) % places.length)
          else if (event.key === 'Enter' && active >= 0) pick(places[active])
          else if (event.key === 'Escape') close()
          else return
          event.preventDefault()
        }}
      />
      {open && (
        <ul id={`${id}-list`} role="listbox" aria-label={`${label} suggestions`}>
          {places.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(event) => {
                event.preventDefault()
                pick(place)
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
