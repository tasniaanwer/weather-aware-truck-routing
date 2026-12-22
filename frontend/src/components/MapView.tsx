import type { Feature, FeatureCollection } from 'geojson'
import {
  AttributionControl,
  type CanvasSource,
  type ExpressionSpecification,
  type GeoJSONSource,
  LngLatBounds,
  Map as MapLibre,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useMemo, useRef, useState } from 'react'
import { clockTime, dayTime, duration } from '../lib/format'
import { bounds, labelPoint, mileAtTime, pointAtMile, sliceRoute } from '../lib/geo'
import { distance, rain, snow, speed, UNIT, type Units, useUnits } from '../lib/units'
import { HeatField } from '../lib/heat'
import { LEVEL_COLOR, LEVEL_LABEL } from '../lib/levels'
import type { Checkpoint, Heatmap, LayerName, Plan, Route } from '../lib/types'

setWorkerUrl(workerUrl)

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const COLOR: ExpressionSpecification = ['get', 'color']

interface Props {
  plan: Plan | null
  selectedId: string | null
  heatmap: Heatmap | null
  layer: LayerName
  hour: number
  focus: Checkpoint | null
  onSelect: (id: string) => void
}

const collection = (features: Feature[]): FeatureCollection => ({
  type: 'FeatureCollection',
  features,
})

/** One line per run of equal risk, so colours change where the risk does. */
function riskLines(route: Route): Feature[] {
  const runs: { from: number; to: number; color: string }[] = []
  for (const c of route.checkpoints) {
    const color = LEVEL_COLOR[c.level]
    const last = runs[runs.length - 1]
    if (last?.color === color) last.to = c.to_mile
    else runs.push({ from: c.from_mile, to: c.to_mile, color })
  }
  return runs.map(({ from, to, color }) => ({
    type: 'Feature',
    properties: { route: route.id, color },
    geometry: { type: 'LineString', coordinates: sliceRoute(route, from, to) },
  }))
}

const checkpointDots = (route: Route): Feature[] =>
  route.checkpoints.map((c, index) => ({
    type: 'Feature',
    properties: {
      route: route.id,
      index,
      color: LEVEL_COLOR[c.level],
      eta: clockTime(c.eta, c.timezone),
    },
    geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
  }))

function element(tag: string, className: string, ...children: (string | Node)[]) {
  const node = document.createElement(tag)
  node.className = className
  node.append(...children)
  return node
}

function popupContent(c: Checkpoint, units: Units) {
  const unit = UNIT[units]
  const swatch = element('i', '')
  swatch.style.background = LEVEL_COLOR[c.level]
  const cause =
    c.level === 'LOW' ? '' : `, from ${c.cause}${c.load_adjusted ? ' with this load' : ''}`
  return element(
    'div',
    'popup',
    element('strong', '', dayTime(c.eta, c.timezone)),
    element('span', 'level', swatch, `${LEVEL_LABEL[c.level]}${cause}`),
    element('span', '', `At ${distance(c.mile, units)}`),
    element(
      'span',
      '',
      `Wind ${speed(c.wind_mph, units)} ${unit.speed}, gusts ${speed(c.gust_mph, units)}`,
    ),
    element(
      'span',
      '',
      `Rain ${rain(c.rain_in_hr, units)} ${unit.rain}, snow ${snow(c.snow_in_hr, units)} ${unit.snow}`,
    ),
  )
}

/** What each route's label says, so the routes can be compared on the map alone. */
function labelContent(route: Route, recommended: boolean, units: Units) {
  const swatch = element('i', '')
  swatch.style.background = LEVEL_COLOR[route.worst_level]
  const worst = LEVEL_LABEL[route.worst_level]
  return [
    ...(recommended ? [element('span', 'route-label-best', 'Recommended')] : []),
    element('b', '', duration(route.duration_s)),
    element('span', '', `${route.name}, ${distance(route.distance_mi, units)}`),
    element('span', 'level', swatch, route.worst_level === 'LOW' ? 'Low risk' : `Up to ${worst}`),
  ]
}

const WORLD = new LngLatBounds([-150, -45], [165, 68])

/** Space the floating panels take up, so routes are centred in the part you can see. */
function coveredEdges(container: HTMLElement) {
  const map = container.getBoundingClientRect()
  const cover = (side: string) =>
    document.querySelector(`[data-covers="${side}"]`)?.getBoundingClientRect()
  const [panel, dock] = [cover('left'), cover('bottom')]
  const beside = panel && panel.right < map.right && panel.top < map.bottom
  return {
    left: beside ? panel.right - map.left : 0,
    bottom: dock ? Math.max(0, map.bottom - dock.top) : 0,
  }
}

/** Fit an area into the uncovered part of the map, with room for the route labels. */
function showArea(map: MapLibre, area: LngLatBounds, duration: number) {
  map.resize() // on phones the map has just grown, and the fit depends on its size
  const { clientWidth, clientHeight } = map.getContainer()
  const covered = coveredEdges(map.getContainer())
  const side = Math.min(95, (clientWidth - covered.left) / 5)
  const end = Math.min(80, (clientHeight - covered.bottom) / 6)
  map.fitBounds(area, {
    padding: {
      top: end,
      right: side,
      bottom: covered.bottom + end / 2,
      left: covered.left + side,
    },
    absolutePadding: true, // keep it, so later moves centre on the visible part too
    maxZoom: 14,
    linear: true,
    duration,
  })
}

function addLayers(map: MapLibre) {
  const empty = { type: 'geojson', data: collection([]) } as const
  map.addSource('routes', empty)
  map.addSource('checkpoints', empty)
  const firstLabel = map.getStyle().layers.find((l) => l.type === 'symbol')?.id
  const round = { 'line-cap': 'round', 'line-join': 'round' } as const
  const add = (id: string, color: string | ExpressionSpecification, width: number) =>
    map.addLayer(
      {
        id,
        type: 'line',
        source: 'routes',
        layout: round,
        paint: { 'line-color': color, 'line-width': width },
      },
      firstLabel,
    )
  add('other-casing', '#ffffff', 5)
  add('other', COLOR, 2.5)
  add('selected-casing', '#12242f', 10)
  add('selected', COLOR, 6)
  // Wide and invisible: an easy target for clicks and taps.
  add('hit', 'rgba(0,0,0,0)', 22)
  map.addLayer({
    id: 'dots',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-color': COLOR,
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 1,
      'circle-radius': 3,
    },
  })
  map.addLayer({
    id: 'etas',
    type: 'symbol',
    source: 'checkpoints',
    layout: {
      'text-field': ['get', 'eta'],
      'text-font': ['Noto Sans Regular'],
      'text-size': 12,
      'text-offset': [0, 1.1],
      'text-anchor': 'top',
      'text-padding': 6,
    },
    paint: { 'text-color': '#12242f', 'text-halo-color': '#ffffff', 'text-halo-width': 1.6 },
  })
}

export default function MapView(props: Props) {
  const { plan, selectedId, heatmap, layer, hour, focus, onSelect } = props
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapLibre | null>(null)
  const [unreachable, setUnreachable] = useState(false)
  const popup = useRef<Popup | null>(null)
  const truck = useRef<Marker | null>(null)
  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null
  const units = useUnits()

  useEffect(() => {
    const instance = new MapLibre({
      container: container.current!,
      style: STYLE,
      attributionControl: false,
      dragRotate: false,
    })
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    instance.addControl(
      new AttributionControl({
        compact: true,
        customAttribution: 'Weather: Open-Meteo. Routing: Valhalla, OSRM',
      }),
      'top-right',
    )
    showArea(instance, WORLD, 0)
    // Single tiles may fail harmlessly; only a missing style leaves the map blank.
    instance.on('error', () => {
      if (!instance.isStyleLoaded() && !instance.getLayer('hit')) setUnreachable(true)
    })
    instance.once('style.load', () => {
      setUnreachable(false)
      addLayers(instance)
      setMap(instance)
    })
    return () => {
      setMap(null)
      instance.remove()
    }
  }, [])

  // Pointer behaviour needs the current plan, so it is rebound when the plan changes.
  useEffect(() => {
    if (!map || !plan) return
    const showCheckpoint = (routeId: string, index: number) => {
      const c = plan.routes.find((r) => r.id === routeId)?.checkpoints[index]
      if (!c) return
      popup.current ??= new Popup({ closeButton: false, offset: 10, maxWidth: '280px' })
      popup.current.setLngLat([c.lon, c.lat]).setDOMContent(popupContent(c, units)).addTo(map)
    }
    const subscriptions = [
      map.on('click', 'hit', (event) => onSelect(event.features![0].properties.route)),
      map.on('mousemove', 'dots', (event) => {
        const { route, index } = event.features![0].properties
        showCheckpoint(route, index)
      }),
      map.on('mouseleave', 'dots', () => void popup.current?.remove()),
      map.on('click', 'dots', (event) => {
        const { route, index } = event.features![0].properties
        showCheckpoint(route, index)
      }),
      map.on('mouseenter', 'hit', () => void (map.getCanvas().style.cursor = 'pointer')),
      map.on('mouseleave', 'hit', () => void (map.getCanvas().style.cursor = '')),
    ]
    return () => {
      subscriptions.forEach((s) => s.unsubscribe())
      popup.current?.remove()
    }
  }, [map, plan, onSelect, units])

  useEffect(() => {
    if (!map || !plan) return
    map.getSource<GeoJSONSource>('routes')!.setData(collection(plan.routes.flatMap(riskLines)))
    map
      .getSource<GeoJSONSource>('checkpoints')!
      .setData(collection(plan.routes.flatMap(checkpointDots)))
    // The credits start open; fold them behind their button so they do not hide a route.
    const credits = map.getContainer().querySelector('.maplibregl-ctrl-attrib')
    credits?.classList.remove('maplibregl-compact-show')
    credits?.removeAttribute('open')
    showArea(map, new LngLatBounds(...bounds(plan.routes)), 900)
  }, [map, plan])

  useEffect(() => {
    if (!map || !plan) return
    const isSelected: ExpressionSpecification = ['==', ['get', 'route'], selectedId ?? '']
    const isOther: ExpressionSpecification = ['!', isSelected]
    map.setFilter('other-casing', isOther)
    map.setFilter('other', isOther)
    map.setFilter('selected-casing', isSelected)
    map.setFilter('selected', isSelected)
    map.setFilter('etas', isSelected)
    map.setPaintProperty('dots', 'circle-radius', ['case', isSelected, 6, 3])
    map.setPaintProperty('dots', 'circle-stroke-width', ['case', isSelected, 2, 1])
    map.setLayoutProperty('dots', 'circle-sort-key', ['case', isSelected, 1, 0])

    const labels = plan.routes.map((route) => {
      const node = element(
        'button',
        `route-label${route.id === selectedId ? ' is-selected' : ''}`,
        ...labelContent(route, route.id === plan.recommendation.route_id, units),
      )
      node.addEventListener('click', (event) => {
        event.stopPropagation()
        onSelect(route.id)
      })
      const others = plan.routes.filter((r) => r !== route)
      return new Marker({ element: node, anchor: 'bottom' })
        .setLngLat(labelPoint(route, others))
        .addTo(map)
    })
    return () => labels.forEach((label) => label.remove())
  }, [map, plan, selectedId, onSelect, units])

  const field = useMemo(() => (plan ? new HeatField(plan.corridor, plan.routes) : null), [plan])

  useEffect(() => {
    if (!map || !field) return
    map.addSource('heat', {
      type: 'canvas',
      canvas: field.canvas,
      coordinates: field.corners,
      animate: false,
    })
    map.addLayer(
      { id: 'heat', type: 'raster', source: 'heat', paint: { 'raster-fade-duration': 0 } },
      'other-casing',
    )
    return () => {
      // The map may already be gone when the page is closing.
      if (!map.style) return
      map.removeLayer('heat')
      map.removeSource('heat')
    }
  }, [map, field])

  useEffect(() => {
    if (!map || !field || !heatmap) return
    field.draw(heatmap.layers[layer], hour)
    // Upload this frame, then stop, so an idle map does no work.
    const source = map.getSource<CanvasSource>('heat')
    source?.play()
    source?.pause()
    map.triggerRepaint()
  }, [map, field, heatmap, layer, hour])

  useEffect(() => {
    if (!map || !plan || !selected) return
    const position = pointAtMile(selected, mileAtTime(selected, plan.departure + hour * 3600))
    truck.current ??= new Marker({ element: element('div', 'truck') })
    truck.current.setLngLat(position).addTo(map)
  }, [map, plan, selected, hour])

  useEffect(() => {
    if (!map || !focus) return
    map.easeTo({ center: [focus.lon, focus.lat], zoom: Math.max(map.getZoom(), 7) })
    popup.current ??= new Popup({ closeButton: false, offset: 10, maxWidth: '280px' })
    popup.current
      .setLngLat([focus.lon, focus.lat])
      .setDOMContent(popupContent(focus, units))
      .addTo(map)
  }, [map, focus, units])

  // A popup describes one route's checkpoint, so it goes when another route is chosen.
  useEffect(() => () => void popup.current?.remove(), [selectedId])

  return (
    <div className="map">
      <div ref={container} className="map-canvas" role="region" aria-label="Route map" />
      {unreachable && (
        <p className="map-message">
          The map background did not load. Check your connection and reload the page.
        </p>
      )}
    </div>
  )
}
