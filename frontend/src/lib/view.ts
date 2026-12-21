import type { StreamEvent } from '../hooks/useVolatoneStream'
import type { FeedRow, RollNote, SeriesPoint } from '../types/view'
import { durationMs } from './mapping'
import { pitchForSlot } from './scale'

/**
 * This is the only place where backend event shape meets UI shape.
 * Pure functions: Testable without rendering.
 */

export const SILENT_LABEL = '—'

function timeOfDay(epochMs: number): string {
  const d = new Date(epochMs)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function deltaPctFor(previousPrice: number | null, price: number): number | null {
  return previousPrice === null ? null : ((price - previousPrice) / previousPrice) * 100
}

export function toSeries(events: readonly StreamEvent[]): SeriesPoint[] {
  let previousPrice: number | null = null
  return events.map((event) => {
    const deltaPct = deltaPctFor(previousPrice, event.price)
    previousPrice = event.price
    return {
      id: String(event.id),
      price: event.price,
      deltaPct,
      note: event.note ? pitchForSlot(event.note.slot) : SILENT_LABEL,
    }
  })
}

/** Newest first (LiveFeed), carrying the engine's epoch time formatted as local HH:MM:SS. */
export function toFeedRows(events: readonly StreamEvent[], limit = 8): FeedRow[] {
  let previousPrice: number | null = null
  return events
    .map((event) => {
      const deltaPct = deltaPctFor(previousPrice, event.price)
      previousPrice = event.price
      return {
        id: String(event.id),
        time: timeOfDay(event.timestamp_ms),
        note: event.note ? pitchForSlot(event.note.slot) : SILENT_LABEL,
        price: event.price,
        deltaPct,
      }
    })
    .slice(-limit)
    .reverse()
}

export function toRollNotes(events: readonly StreamEvent[]): RollNote[] {
  return events.flatMap((event) => {
    if (event.note === null) return []

    const note = event.note
    return [
      {
        id: String(event.id),
        pitch: pitchForSlot(note.slot),
        intensity: note.intensity,
        durationMs: durationMs(note.regime),
        timestampMs: event.timestamp_ms,
        arrivedMs: event.arrivedAt,
      },
    ]
  })
}
