import { describe, expect, it } from 'vitest'

import { SLOT_COUNT } from './scale'
import { parseTickAndNote } from './parse'

const valid = {
  type: 'tick_and_note',
  timestamp_ms: 1_700_000_000_000,
  price: 65000.5,
  note: { slot: 1, intensity: 0.8, regime: 0, pan: 0 },
}

const nonFiniteRegime = JSON.stringify(valid).replace('"regime":0', '"regime":1e999')

describe('parseTickAndNote', () => {
  it('round-trips a valid message with a note', () => {
    expect(parseTickAndNote(JSON.stringify(valid))).toEqual(valid)
  })

  it('accepts a silent message', () => {
    const silent = { ...valid, note: null }
    expect(parseTickAndNote(JSON.stringify(silent))).toEqual(silent)
  })

  it.each([
    ['malformed JSON', '{"type":'],
    ['wrong type', JSON.stringify({ ...valid, type: 'other' })],
    ['missing note', JSON.stringify({ type: 'tick_and_note', timestamp_ms: 1, price: 1 })],
    ['zero price', JSON.stringify({ ...valid, price: 0 })],
    ['negative slot', JSON.stringify({ ...valid, note: { ...valid.note, slot: -1 } })],
    ['slot at SLOT_COUNT', JSON.stringify({ ...valid, note: { ...valid.note, slot: SLOT_COUNT } })],
    ['fractional slot', JSON.stringify({ ...valid, note: { ...valid.note, slot: 2.5 } })],
    ['intensity above 1', JSON.stringify({ ...valid, note: { ...valid.note, intensity: 1.2 } })],
    ['pan below -1', JSON.stringify({ ...valid, note: { ...valid.note, pan: -1.5 } })],
    ['non-finite regime', nonFiniteRegime],
    ['regime above range', JSON.stringify({ ...valid, note: { ...valid.note, regime: 2 } })],
  ])('returns null for %s', (_label, text) => {
    expect(parseTickAndNote(text)).toBeNull()
  })
})
