import type { Route } from './types'

type LonLat = [number, number]

/** Index of the last mile mark at or before `mile`. */
function indexAt(marks: number[], mile: number) {
  let low = 0
  let high = marks.length - 1
  while (low < high) {
    const middle = (low + high + 1) >> 1
    if (marks[middle] <= mile) low = middle
    else high = middle - 1
  }
  return low
}

export function pointAtMile(route: Route, mile: number): LonLat {
  const { coordinates, coordinate_miles: marks } = route
  const i = indexAt(marks, mile)
  if (i === marks.length - 1) return coordinates[i]
  const span = marks[i + 1] - marks[i]
  const t = span ? Math.max(0, (mile - marks[i]) / span) : 0
  const [a, b] = [coordinates[i], coordinates[i + 1]]
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
}

/** The part of the route between two mile marks, with exact end points. */
export function sliceRoute(route: Route, from: number, to: number): LonLat[] {
  const inside = route.coordinates.filter((_, i) => {
    const mile = route.coordinate_miles[i]
    return mile > from && mile < to
  })
  return [pointAtMile(route, from), ...inside, pointAtMile(route, to)]
}

/** How far along the truck is, read from the checkpoint ETAs. */
export function mileAtTime(route: Route, unix: number) {
  const points = route.checkpoints
  const next = points.findIndex((c) => c.eta > unix)
  if (next === 0) return 0
  if (next === -1) return points[points.length - 1].mile
  const [a, b] = [points[next - 1], points[next]]
  return a.mile + ((b.mile - a.mile) * (unix - a.eta)) / (b.eta - a.eta)
}

/** The spot on a route farthest from every other route, so its label stands clear. */
export function labelPoint(route: Route, others: Route[]): LonLat {
  const samples = (r: Route) =>
    Array.from({ length: 41 }, (_, i) => pointAtMile(r, (r.distance_mi * i) / 40))
  const rivals = others.flatMap(samples)
  let best = pointAtMile(route, route.distance_mi / 2)
  let bestGap = -1
  for (const point of samples(route).slice(6, 35)) {
    const gap = Math.min(
      ...rivals.map((p) => Math.hypot((p[0] - point[0]) * 0.78, p[1] - point[1])),
    )
    if (Number.isFinite(gap) && gap > bestGap) [best, bestGap] = [point, gap]
  }
  return best
}

export function bounds(routes: Route[]): [LonLat, LonLat] {
  let [west, south, east, north] = [180, 90, -180, -90]
  for (const route of routes)
    for (const [lon, lat] of route.coordinates) {
      west = Math.min(west, lon)
      east = Math.max(east, lon)
      south = Math.min(south, lat)
      north = Math.max(north, lat)
    }
  return [
    [west, south],
    [east, north],
  ]
}
