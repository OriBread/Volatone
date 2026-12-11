import engineScale from '../fixtures/engine-scale.json'

export type SidebarMode = 'overview' | 'detail'

/** Narrowest the sidebar can be; also the overview width. */
export const SIDEBAR_MIN_PX = 280
/** Widest the sidebar can be, as a percentage of the viewport width. */
export const SIDEBAR_MAX_VW = 40
/** Width the chevron opens the sidebar to. */
export const SIDEBAR_DETAIL_PX = 600
/** At or above this width the sidebar shows the detail view. */
export const SIDEBAR_DETAIL_THRESHOLD_PX = 400

/** Playhead position as a percentage of the roll's width. */
export const PLAYHEAD_X_PERCENT = 25

/** Time a note takes to travel from the right edge of the roll to the playhead. */
export const TRAVEL_MS = 4000

/* -- Roll pitch lanes ------------------------------------------------------------- */

const PITCH_CLASSES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
const NATURAL_CLASSES = new Set(['C', 'D', 'E', 'F', 'G', 'A', 'B'])

/** Engine spellings are flattened (Eb3, Bb3): map them onto sharp lanes. */
const FLAT_TO_SHARP: Record<string, string> = {
  Db: 'C#',
  Eb: 'D#',
  Gb: 'F#',
  Ab: 'G#',
  Bb: 'A#',
}

const SHARP_TO_SEMITONE: Record<string, number> = {
  C: 0,
  'C#': 1,
  D: 2,
  'D#': 3,
  E: 4,
  F: 5,
  'F#': 6,
  G: 7,
  'G#': 8,
  A: 9,
  'A#': 10,
  B: 11,
}

/** Convert 'Eb5' to 'D#5'. Octave parsing supports negative and
 * multi-digit octaves rather than relying on the final character.
 */
export function normalizePitch(pitch: string): string {
  const match = /^([A-G][#b]?)(-?\d+)$/.exec(pitch)
  if (match === null) return pitch // not a recognizable pitch: pass through; the lane lookup will miss
  return `${FLAT_TO_SHARP[match[1]] ?? match[1]}${match[2]}`
}

/**
 * Convert scientific pitch notation into a MIDI-style integer.
 */
export function pitchToMidi(pitch: string): number {
  const match = /^([A-G][#b]?)(-?\d+)$/.exec(normalizePitch(pitch))
  if (match === null) throw new Error(`Unknown pitch "${pitch}"`)

  const semitone = PITCH_CLASSES.indexOf(match[1])
  if (semitone === -1) throw new Error(`Unknown pitch "${pitch}"`)

  const octave = Number(match[2])
  return (octave + 1) * 12 + semitone
}

export interface LaneSpec {
  pitch: string
  accidental: boolean
  /** Top edge of the lane as % of roll height (0 = top). */
  topPct: number
  /** Lane height as % of roll height. */
  heightPct: number
}

/**
 * Generate chromatic lanes for every pitch in the range of the engine scale.
 *
 * Naturals take full lanes. Accidentals are thinner rows positioned between
 * flanking natural pitches. The result is shared by the frame and notes layer.
 */
export function rollPitchRange(pitches: readonly string[]): LaneSpec[] {
  if (pitches.length === 0) {
    throw new Error('Cannot create a piano roll without engine pitches')
  }

  const midiPitches = pitches.map(pitchToMidi)
  const lowestMidi = Math.min(...midiPitches)
  const highestMidi = Math.max(...midiPitches)

  const semitones: {
    pitch: string
    accidental: boolean
    naturalRow: number | null
  }[] = []

  let naturalCount = 0

  for (let midi = lowestMidi; midi <= highestMidi; midi++) {
    const pitchClass = PITCH_CLASSES[((midi % 12) + 12) % 12]
    const octave = Math.floor(midi / 12) - 1
    const pitch = `${pitchClass}${octave}`
    const accidental = !NATURAL_CLASSES.has(pitchClass)

    semitones.push({
      pitch,
      accidental,
      naturalRow: accidental ? null : naturalCount++,
    })
  }

  const naturalHeight = 100 / naturalCount
  const accidentalHeight = naturalHeight * 0.5

  const lanes = semitones.map((semitone, index): LaneSpec => {
    if (semitone.naturalRow !== null) {
      const row = semitone.naturalRow
      return {
        pitch: semitone.pitch,
        accidental: false,
        topPct: (naturalCount - 1 - row) * naturalHeight,
        heightPct: naturalHeight,
      }
    }

    let lowerNaturalRow = -1
    for (let i = index - 1; i >= 0; i--) {
      const row = semitones[i].naturalRow
      if (row !== null) {
        lowerNaturalRow = row
        break
      }
    }

    const boundary =
      lowerNaturalRow === -1
        ? 0
        : (naturalCount - 1 - lowerNaturalRow) * naturalHeight + naturalHeight

    return {
      pitch: semitone.pitch,
      accidental: true,
      topPct: Math.max(0, Math.min(boundary - accidentalHeight / 2, 100 - accidentalHeight)),
      heightPct: accidentalHeight,
    }
  })

  return lanes.sort((a, b) => a.topPct - b.topPct)
}

/** Canonical lanes derived from the engine scale fixture.  */
export const ROLL_LANES = rollPitchRange(engineScale.notes)

/** Canonical lookup used by the notes layer. */
export const LANE_BY_PITCH: ReadonlyMap<string, LaneSpec> = new Map(
  ROLL_LANES.map((lane) => [lane.pitch, lane]),
)
