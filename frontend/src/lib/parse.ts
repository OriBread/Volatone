import type { NoteEvent, TickAndNote } from '../types/events'
import { REGIME_CLIP } from './mapping'
import { SLOT_COUNT } from './scale'

const isNumber = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value)

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null

const isNoteEvent = (value: unknown): value is NoteEvent => {
  if (!isRecord(value)) return false

  return (
    Number.isInteger(value.slot) &&
    typeof value.slot === 'number' &&
    value.slot >= 0 &&
    value.slot < SLOT_COUNT &&
    isNumber(value.intensity) &&
    value.intensity >= 0 &&
    value.intensity <= 1 &&
    isNumber(value.regime) &&
    value.regime >= -REGIME_CLIP &&
    value.regime <= REGIME_CLIP &&
    isNumber(value.pan) &&
    value.pan >= -1 &&
    value.pan <= 1
  )
}

/** Turn raw WebSocket text into a TickAndNote, or null if it isn't one. */
export function parseTickAndNote(text: string): TickAndNote | null {
  let raw: unknown

  try {
    raw = JSON.parse(text)
  } catch {
    return null
  }

  if (
    !isRecord(raw) ||
    raw.type !== 'tick_and_note' ||
    !isNumber(raw.timestamp_ms) ||
    !isNumber(raw.price) ||
    raw.price <= 0 ||
    !Object.prototype.hasOwnProperty.call(raw, 'note')
  ) {
    return null
  }

  const note = raw.note
  if (note !== null && !isNoteEvent(note)) return null

  return {
    type: 'tick_and_note',
    timestamp_ms: raw.timestamp_ms,
    price: raw.price,
    note:
      note === null
        ? null
        : {
            slot: note.slot,
            intensity: note.intensity,
            regime: note.regime,
            pan: note.pan,
          },
  }
}
