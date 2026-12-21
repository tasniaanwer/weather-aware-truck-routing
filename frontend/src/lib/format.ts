const formatters = new Map<string, Intl.DateTimeFormat>()

function formatter(timeZone: string, options: Intl.DateTimeFormatOptions) {
  const key = timeZone + JSON.stringify(options)
  let found = formatters.get(key)
  if (!found) {
    found = new Intl.DateTimeFormat('en-US', { timeZone, ...options })
    formatters.set(key, found)
  }
  return found
}

/** "Mon 2:40 PM CST" in the timezone of the place it describes. */
export const dayTime = (unix: number, timeZone: string) =>
  formatter(timeZone, {
    weekday: 'short',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  })
    .format(unix * 1000)
    .replace(',', '')

/** "Mon, Dec 21, 8:00 AM CST": with the date, for departures days ahead. */
export const dateTime = (unix: number, timeZone: string) =>
  formatter(timeZone, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }).format(unix * 1000)

export const clockTime = (unix: number, timeZone: string) =>
  formatter(timeZone, { hour: 'numeric', minute: '2-digit' }).format(unix * 1000)

export function duration(seconds: number) {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`
}

export const miles = (value: number) =>
  `${value.toLocaleString('en-US', { maximumFractionDigits: value < 10 ? 1 : 0 })} mi`
