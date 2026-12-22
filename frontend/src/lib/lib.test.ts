import { describe, expect, it } from 'vitest'
import { dayTime, duration } from './format'
import { labelPoint, mileAtTime, pointAtMile, sliceRoute } from './geo'
import { COLOR_TABLE } from './heat'
import type { Checkpoint, Route } from './types'

const checkpoint = (mile: number, eta: number) => ({ mile, eta }) as Checkpoint
const route = (lat = 40): Route =>
  ({
    distance_mi: 100,
    coordinates: [[-100, lat], [-99, lat], [-98, lat]],
    coordinate_miles: [0, 50, 100],
    checkpoints: [checkpoint(0, 1000), checkpoint(50, 2000), checkpoint(100, 4000)],
  }) as unknown as Route

describe('route geometry', () => {
  it('finds a point by mile and clamps at the ends', () => {
    expect(pointAtMile(route(), 25)).toEqual([-99.5, 40])
    expect(pointAtMile(route(), -5)).toEqual([-100, 40])
    expect(pointAtMile(route(), 500)).toEqual([-98, 40])
  })
  it('slices with exact end points', () => {
    expect(sliceRoute(route(), 25, 75)).toEqual([[-99.5, 40], [-99, 40], [-98.5, 40]])
  })
  it('follows checkpoint ETAs, not average speed', () => {
    expect([0, 1500, 3000, 9000].map((t) => mileAtTime(route(), t))).toEqual([0, 25, 75, 100])
  })
  it('labels a lone route at its middle', () => {
    expect(labelPoint(route(), [])).toEqual([-99, 40])
  })
})

describe('formatting', () => {
  it('shows the time where the truck is', () => {
    expect(dayTime(1_767_222_000, 'America/Denver')).toBe('Wed 4:00 PM MST')
    expect(dayTime(1_767_222_000, 'America/Chicago')).toBe('Wed 5:00 PM CST')
  })
  it('rounds durations without showing 60 minutes', () => {
    expect(duration(3599)).toBe('1 h 0 min')
    expect(duration(1500)).toBe('25 min')
  })
})

describe('heat colours', () => {
  it('starts each level on its own colour', () => {
    expect([...COLOR_TABLE.slice(300 * 4, 300 * 4 + 3)]).toEqual([0xd1, 0x25, 0x3c])
  })
})

describe('units', () => {
  it('shows figures in the chosen units and sends pounds', async () => {
    const { distance, fromWeight, rain, snow, speed, weight } = await import('./units')
    expect(distance(100, 'us')).toBe('100 mi')
    expect(distance(100, 'metric')).toBe('161 km')
    expect(distance(2.5, 'metric')).toBe('4 km')
    expect(speed(25, 'metric')).toBe('40.2')
    expect(rain(0.25, 'metric')).toBe('6.4')
    expect(snow(1, 'metric')).toBe('2.5')
    expect(fromWeight(20000, 'metric')).toBe(44092)
    expect(weight(44092, 'metric')).toBe('20,000 kg')
  })
})
