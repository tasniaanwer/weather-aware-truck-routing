import { createContext, useContext } from 'react'

/**
 * How figures are shown. The server always works in miles, mph, inches and pounds,
 * the units the risk rules are written in; only what the driver reads changes.
 */
export type Units = 'us' | 'metric'

export const KM_PER_MI = 1.609344
export const KG_PER_LB = 0.45359237
const MM_PER_IN = 25.4
const STORAGE_KEY = 'units'
const MILES_REGIONS = new Set(['US', 'LR', 'MM']) // still on miles and pounds

export const UNIT = {
  us: {
    distance: 'mi',
    speed: 'mph',
    rain: 'in/hr',
    snow: 'in/hr',
    weight: 'lb',
  },
  metric: {
    distance: 'km',
    speed: 'km/h',
    rain: 'mm/h',
    snow: 'cm/h',
    weight: 'kg',
  },
} as const

export const UnitsContext = createContext<Units>('us')
export const useUnits = () => useContext(UnitsContext)

/** The driver's last choice, or the usual units where their browser is set up. */
export function startingUnits(): Units {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'us' || saved === 'metric') return saved
  } catch {
    // storage blocked; fall through
  }
  try {
    const region = new Intl.Locale(navigator.language).maximize().region
    return !region || MILES_REGIONS.has(region) ? 'us' : 'metric'
  } catch {
    return 'us'
  }
}

export function saveUnits(units: Units) {
  try {
    localStorage.setItem(STORAGE_KEY, units)
  } catch {
    // the choice lasts for this visit only
  }
}

const number = (value: number, digits: number) =>
  value.toLocaleString('en-US', {
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
  })

/** Rounds half up even when the conversion lands a hair below, as 0.25 in = 6.35 mm does. */
const fixed = (value: number, digits: number) =>
  (Math.round(value * 10 ** digits + 1e-9) / 10 ** digits).toFixed(digits)

export const toDistance = (mi: number, units: Units) => (units === 'us' ? mi : mi * KM_PER_MI)

/** "539 mi" or "867 km"; one decimal under 10. */
export function distance(mi: number, units: Units) {
  const value = toDistance(mi, units)
  return `${number(value, value < 10 ? 1 : 0)} ${UNIT[units].distance}`
}

export const speed = (mph: number, units: Units) => fixed(units === 'us' ? mph : mph * KM_PER_MI, 1)

export const rain = (inches: number, units: Units) =>
  units === 'us' ? fixed(inches, 2) : fixed(inches * MM_PER_IN, 1)

export const snow = (inches: number, units: Units) =>
  units === 'us' ? fixed(inches, 2) : fixed((inches * MM_PER_IN) / 10, 1)

export const toWeight = (lb: number, units: Units) =>
  units === 'us' ? lb : Math.round(lb * KG_PER_LB)

export const fromWeight = (value: number, units: Units) =>
  units === 'us' ? value : Math.round(value / KG_PER_LB)

export const weight = (lb: number, units: Units) =>
  `${toWeight(lb, units).toLocaleString('en-US')} ${UNIT[units].weight}`
