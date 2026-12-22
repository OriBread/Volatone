import { describe, expect, it } from 'vitest'

import fixture from '../fixtures/engine-scale.json'
import { LANE_BY_PITCH, normalizePitch, pitchToMidi, ROLL_LANES } from './layout'

describe('engine scale ↔ roll lanes contract', () => {
  it('gives every engine scale note exactly one lane', () => {
    for (const pitch of fixture.notes) {
      const normalized = normalizePitch(pitch)
      const matchingLanes = ROLL_LANES.filter((lane) => lane.pitch === normalized)

      expect(matchingLanes, `missing or duplicate lane for ${pitch}`).toHaveLength(1)
      expect(LANE_BY_PITCH.get(normalized), `missing lookup entry for ${pitch}`).toBe(
        matchingLanes[0],
      )
    }
  })

  it('does not leave ghost lanes outside the engine pitch range', () => {
    const range = fixture.notes.map(pitchToMidi)
    const lowestMidi = Math.min(...range)
    const highestMidi = Math.max(...range)

    for (const lane of ROLL_LANES) {
      const midi = pitchToMidi(lane.pitch)

      expect(midi, `lane ${lane.pitch} is outside the C4-to-Bb5 range`).toBeGreaterThanOrEqual(
        lowestMidi,
      )

      expect(midi, `lane ${lane.pitch} is outside the C4-to-Bb5 range`).toBeLessThanOrEqual(
        highestMidi,
      )
    }
  })

  it('spans the complete range from C4 through Bb5', () => {
    expect(pitchToMidi('C4')).toBe(60)
    expect(pitchToMidi('Bb5')).toBe(82)

    expect(LANE_BY_PITCH.has('C4')).toBe(true)
    expect(LANE_BY_PITCH.has('C5')).toBe(true)
    expect(LANE_BY_PITCH.has('D#5')).toBe(true)
    expect(LANE_BY_PITCH.has('A#5')).toBe(true)
  })

  it('contains no duplicate lane pitches', () => {
    const laneNames = ROLL_LANES.map((lane) => lane.pitch)
    expect(new Set(laneNames).size).toBe(laneNames.length)
  })

  it('spaces pitches by semitone distance, including adjacent natural notes', () => {
    const laneFor = (pitch: string) => {
      const lane = ROLL_LANES.find((entry) => entry.pitch === pitch)
      if (lane === undefined) throw new Error(`Missing lane for ${pitch}`)
      return lane
    }

    const c4 = laneFor('C4')
    const d4 = laneFor('D4')
    const e4 = laneFor('E4')
    const f4 = laneFor('F4')

    expect(Math.abs(c4.topPct - d4.topPct)).toBeCloseTo(c4.heightPct * 2)
    expect(Math.abs(e4.topPct - f4.topPct)).toBeCloseTo(e4.heightPct)
  })
})

describe('normalizePitch', () => {
  it('maps flat engine spellings onto sharp lanes', () => {
    expect(normalizePitch('Eb3')).toBe('D#3')
    expect(normalizePitch('Bb4')).toBe('A#4')
    expect(normalizePitch('C4')).toBe('C4')
  })

  it('keeps multi-digit octaves intact', () => {
    expect(normalizePitch('C10')).toBe('C10')
    expect(normalizePitch('Db10')).toBe('C#10')
  })

  it('keeps negative octaves intact', () => {
    expect(normalizePitch('C-1')).toBe('C-1')
    expect(normalizePitch('Bb-1')).toBe('A#-1')
  })

  it('passes through unrecognizable input instead of crashing', () => {
    expect(normalizePitch('H7')).toBe('H7')
  })
})
