import type { Heatmap, Place, Plan, PlanRequest } from './types'

async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/${path}`, {
      signal,
      ...(body !== undefined && {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Error('Could not reach the server. Check your connection and try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    throw new Error(data?.error ?? 'The server had a problem. Try again shortly.')
  }
  return data as T
}

export const searchPlaces = (query: string, signal?: AbortSignal) =>
  request<{ places: Place[] }>(`geocode?q=${encodeURIComponent(query)}`, undefined, signal).then(
    (data) => data.places,
  )

export const fetchPlan = (trip: PlanRequest, signal?: AbortSignal) =>
  request<Plan>('plan', trip, signal)

export const fetchHeatmap = (plan: Plan, signal?: AbortSignal) =>
  request<Heatmap>(
    'heatmap',
    { points: plan.corridor.points, departure: plan.departure, load_lb: plan.load_lb },
    signal,
  )
