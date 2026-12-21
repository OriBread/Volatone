import { describe, expect, it } from 'vitest'

import { pitchForSlot, SCALE_NOTES, SLOT_COUNT } from './scale'

describe('scale', () => {
  it('matches the fixture note count', () => {
    expect(SLOT_COUNT).toBe(SCALE_NOTES.length)
  })

  it('maps slot zero to the first note', () => {
    expect(pitchForSlot(0)).toBe(SCALE_NOTES[0])
  })

  it.each([-1, SLOT_COUNT, 1.5])('throws RangeError for slot %s', (slot) => {
    expect(() => pitchForSlot(slot)).toThrow(RangeError)
  })
})
