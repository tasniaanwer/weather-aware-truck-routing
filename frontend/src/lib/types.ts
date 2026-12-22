export type LevelName = 'LOW' | 'MODERATE' | 'HIGH' | 'SEVERE' | 'NO_TRAVEL'
export type LayerName = 'risk' | 'wind' | 'rain' | 'snow'

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface Checkpoint {
  mile: number
  from_mile: number
  to_mile: number
  lat: number
  lon: number
  eta: number
  timezone: string
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
  level: LevelName
  cause: 'wind' | 'rain' | 'snow'
  load_adjusted: boolean
}

export interface Route {
  id: string
  name: string
  truck_restricted: boolean
  distance_mi: number
  duration_s: number
  miles_by_level: Record<LevelName, number>
  average_risk: number
  worst_level: LevelName
  checkpoints: Checkpoint[]
  coordinates: [number, number][]
  coordinate_miles: number[]
}

export interface Corridor {
  points: { lat: number; lon: number }[]
  spacing_mi: number
}

export interface Plan {
  departure: number
  origin_timezone: string
  load_lb: number
  interval_mi: number
  routes: Route[]
  recommendation: {
    route_id: string | null
    reason: string
    /** Set when the reason compares distances, to show them in the driver's units. */
    distances: { level: string; best_mi: number; next_mi: number } | null
  }
  notice: string | null
  corridor: Corridor
}

/** Severity (0-5) by layer, then grid point, then hour after departure. */
export interface Heatmap {
  hours: number
  layers: Record<LayerName, number[][]>
}

export interface PlanRequest {
  origin: Place
  destination: Place
  departure_local: string
  load_lb: number
  interval_mi: number
}
