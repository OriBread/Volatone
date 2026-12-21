import engineScale from '../fixtures/engine-scale.json'

export const SCALE_NOTES: readonly string[] = engineScale.notes
export const SLOT_COUNT = SCALE_NOTES.length

export function pitchForSlot(slot: number): string {
  if (!Number.isInteger(slot) || slot < 0 || slot >= SLOT_COUNT) {
    throw new RangeError(`Invalid scale slot: ${slot}`)
  }

  return SCALE_NOTES[slot]
}
