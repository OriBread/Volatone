import { describe, expect, it } from 'vitest'

import type { StreamEvent } from '../hooks/useVolatoneStream'
import { durationMs } from './mapping'
import { pitchForSlot } from './scale'
import { SILENT_LABEL, toFeedRows, toRollNotes, toSeries } from './view'

const slot = 1
const regime = 0

const events: StreamEvent[] = [
  {
    type: 'tick_and_note',
    timestamp_ms: 1_700_000_000_000,
    price: 100,
    note: null,
    id: 1,
    arrivedAt: 10,
  },
  {
    type: 'tick_and_note',
    timestamp_ms: 1_700_000_001_000,
    price: 101,
    note: { slot, intensity: 0.8, regime, pan: 0 },
    id: 2,
    arrivedAt: 20,
  },
]

describe('view mappings', () => {
  it('omits silent events from roll notes and maps sounding notes', () => {
    const notes = toRollNotes(events)

    expect(notes).toHaveLength(1)
    expect(notes[0]).toMatchObject({
      pitch: pitchForSlot(slot),
      intensity: 0.8,
      durationMs: durationMs(regime),
    })
  })

  it('keeps silent events in the series and feed with the silent label', () => {
    const series = toSeries(events)
    const feedRows = toFeedRows(events)

    expect(series).toHaveLength(2)
    expect(series.find((point) => point.id === '1')?.note).toBe(SILENT_LABEL)

    expect(feedRows).toHaveLength(2)
    expect(feedRows.find((row) => row.id === '1')?.note).toBe(SILENT_LABEL)
  })
})
