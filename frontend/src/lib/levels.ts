import type { LayerName, LevelName } from './types'

export const LEVELS: LevelName[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

export const LEVEL_LABEL: Record<LevelName, string> = {
  LOW: 'Low',
  MODERATE: 'Moderate',
  HIGH: 'High',
  SEVERE: 'Severe',
  NO_TRAVEL: 'No Travel',
}

export const LEVEL_COLOR: Record<LevelName, string> = {
  LOW: '#2f9e6e',
  MODERATE: '#e8b90c',
  HIGH: '#f07a1a',
  SEVERE: '#d1253c',
  NO_TRAVEL: '#8e35e0',
}

export const LAYER_LABEL: Record<LayerName, string> = {
  risk: 'All risk',
  wind: 'Wind',
  rain: 'Rain',
  snow: 'Snow',
}
