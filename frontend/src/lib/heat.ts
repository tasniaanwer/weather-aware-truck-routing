import { LEVEL_COLOR, LEVELS } from './levels'
import { pointAtMile } from './geo'
import type { Corridor, Route } from './types'

const MAX_SIDE = 420 // canvas pixels; the map scales it up smoothly
const REACH = 1.6 // how far a point spreads, in grid spacings
const MIN_HALF_WIDTH_MI = 30 // how far the corridor extends either side of a route
const STEPS = 100 // colour table entries per level

const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
const smoothstep = (low: number, high: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - low) / (high - low)))
  return t * t * (3 - 2 * t)
}

/** Severity 0-5 to RGBA. Each level keeps its own colour and blends only near its top. */
export const COLOR_TABLE = (() => {
  const table = new Uint8ClampedArray(LEVELS.length * STEPS * 4)
  for (let i = 0; i < LEVELS.length * STEPS; i++) {
    const level = Math.floor(i / STEPS)
    const part = (i % STEPS) / STEPS
    const from = rgb(LEVEL_COLOR[LEVELS[level]])
    const to = rgb(LEVEL_COLOR[LEVELS[Math.min(level + 1, LEVELS.length - 1)]])
    const mix = smoothstep(0.8, 1, part) * 0.5
    from.forEach((c, channel) => (table[i * 4 + channel] = c + (to[channel] - c) * mix))
    table[i * 4 + 3] = 255 * (level === 0 ? 0.1 + 0.35 * part : 0.66)
  }
  return table
})()

/**
 * Spreads grid-point values over a canvas.
 *
 * All geometry is worked out once, here. Drawing a frame is then a single pass over
 * flat arrays, which is what keeps the forecast slider smooth.
 */
export class HeatField {
  readonly canvas = document.createElement('canvas')
  /** Corners in the order MapLibre wants: top left, top right, bottom right, bottom left. */
  readonly corners: [[number, number], [number, number], [number, number], [number, number]]
  private readonly context: CanvasRenderingContext2D
  private readonly image: ImageData
  private readonly pixels: Uint32Array
  private readonly weights: Float32Array
  private readonly starts: Uint32Array
  private readonly opacity: Float32Array
  private readonly values: Float32Array

  constructor({ points, spacing_mi }: Corridor, routes: Route[]) {
    const lats = points.map((p) => p.lat)
    const lons = points.map((p) => p.lon)
    const middle = (Math.min(...lats) + Math.max(...lats)) / 2
    const padLat = (spacing_mi / 69) * REACH
    const padLon = padLat / Math.cos((middle * Math.PI) / 180)
    const [west, east] = [Math.min(...lons) - padLon, Math.max(...lons) + padLon]
    const [south, north] = [Math.min(...lats) - padLat, Math.max(...lats) + padLat]
    const top = mercator(north)
    const spanX = ((east - west) * Math.PI) / 180
    const spanY = top - mercator(south)
    const scale = MAX_SIDE / Math.max(spanX, spanY)
    const width = Math.max(2, Math.round(spanX * scale))
    const height = Math.max(2, Math.round(spanY * scale))

    this.corners = [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ]
    this.canvas.width = width
    this.canvas.height = height
    this.context = this.canvas.getContext('2d')!
    this.image = this.context.createImageData(width, height)

    const pixels: number[] = []
    const weights: number[] = []
    const totals = new Float32Array(width * height)
    this.starts = new Uint32Array(points.length + 1)
    /** Visit every pixel within `reach` miles of a place, with its distance in miles. */
    const around = (
      lon: number,
      lat: number,
      reach: number,
      visit: (pixel: number, gap: number) => void,
    ) => {
      const x = ((lon - west) / (east - west)) * width
      const y = ((top - mercator(lat)) / spanY) * height
      // Mercator stretches with latitude, so a mile is a different size on each row.
      const mile = (Math.PI / 180 / 69 / Math.cos((lat * Math.PI) / 180)) * scale
      const r = reach * mile
      for (let row = Math.max(0, Math.floor(y - r)); row < Math.min(height, y + r); row++)
        for (let col = Math.max(0, Math.floor(x - r)); col < Math.min(width, x + r); col++) {
          const gap = Math.hypot(col + 0.5 - x, row + 0.5 - y) / mile
          if (gap <= reach) visit(row * width + col, gap)
        }
    }

    points.forEach((point, index) => {
      around(point.lon, point.lat, spacing_mi * REACH, (pixel, gap) => {
        const weight = Math.exp(-4 * (gap / spacing_mi) ** 2)
        pixels.push(pixel)
        weights.push(weight)
        totals[pixel] += weight
      })
      this.starts[index + 1] = pixels.length
    })

    const halfWidth = Math.max(MIN_HALF_WIDTH_MI, spacing_mi)
    const routeGap = new Float32Array(width * height).fill(Infinity)
    for (const route of routes) {
      const count = Math.ceil(route.distance_mi / (halfWidth / 6))
      for (let i = 0; i <= count; i++) {
        const [lon, lat] = pointAtMile(route, (route.distance_mi * i) / count)
        around(lon, lat, halfWidth, (pixel, gap) => {
          if (gap < routeGap[pixel]) routeGap[pixel] = gap
        })
      }
    }
    this.pixels = Uint32Array.from(pixels)
    this.weights = Float32Array.from(weights, (w, i) => w / totals[pixels[i]])
    // Solid near the road, fading out to the edge of the corridor.
    this.opacity = routeGap.map((gap, i) =>
      totals[i] > 0 ? 1 - smoothstep(0.5, 1, gap / halfWidth) : 0,
    )
    this.values = new Float32Array(width * height)
  }

  /** Paint one moment. `hour` may be fractional; neighbouring hours are blended. */
  draw(series: number[][], hour: number) {
    const { values, pixels, weights, starts, opacity, image } = this
    const before = Math.floor(hour)
    const after = Math.ceil(hour)
    const t = hour - before
    values.fill(0)
    for (let p = 0; p < series.length; p++) {
      const value = series[p][before] * (1 - t) + series[p][after] * t
      for (let i = starts[p]; i < starts[p + 1]; i++) values[pixels[i]] += value * weights[i]
    }
    const last = LEVELS.length * STEPS - 1
    for (let i = 0, out = 0; i < values.length; i++, out += 4) {
      const entry = Math.min(last, Math.floor(values[i] * STEPS + 0.01)) * 4
      image.data[out] = COLOR_TABLE[entry]
      image.data[out + 1] = COLOR_TABLE[entry + 1]
      image.data[out + 2] = COLOR_TABLE[entry + 2]
      image.data[out + 3] = COLOR_TABLE[entry + 3] * opacity[i]
    }
    this.context.putImageData(image, 0, 0)
  }
}
